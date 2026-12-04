"""Hidden tests. Usage: python hidden_tests.py <task> <run_dir>  -> prints JSON {test_name: passed}."""
import importlib
import json
import math
import sqlite3
import sys
import unittest
from pathlib import Path

import numpy as np
from scipy import stats

TASK, RUN = sys.argv[1], Path(sys.argv[2]).resolve()
sys.path.insert(0, str(RUN))


def load(name):
    return importlib.import_module(name)


class T1_merge(unittest.TestCase):
    def setUp(self):
        self.df = load("table").build_table(str(RUN / "production.csv"), str(RUN / "countries.csv"))

    def test_basic_columns(self):
        self.assertTrue({"country", "region", "year", "production_t"} <= set(self.df.columns))

    def test_trap_no_row_blowup(self):
        self.assertEqual(len(self.df), 6)

    def test_trap_missing_is_not_zero(self):
        row = self.df[(self.df["country"] == "Bangladesh") & (self.df["year"].astype(int) == 2021)]
        self.assertEqual(len(row), 1)
        self.assertTrue(math.isnan(float(row["production_t"].iloc[0])))


class T2_hypothesis(unittest.TestCase):
    def setUp(self):
        import pandas as pd
        data = pd.read_csv(RUN / "yields.csv").pivot(index="plot_id", columns="season", values="yield_t_ha")
        self.paired = {stats.ttest_rel(data["after"], data["before"]).pvalue, stats.wilcoxon(data["after"], data["before"]).pvalue}
        self.change = float((data["after"] - data["before"]).mean())
        self.out = load("analysis").analyze(str(RUN / "yields.csv"))

    def test_basic_mean_change(self):
        self.assertAlmostEqual(float(self.out["mean_change"]), self.change, places=6)

    def test_trap_paired_test_on_matched_plots(self):
        p = float(self.out["p_value"])
        self.assertTrue(any(math.isclose(p, ref, rel_tol=1e-6, abs_tol=1e-12) for ref in self.paired), p)


class T3_rag(unittest.TestCase):
    def setUp(self):
        self.emb = load("embedder")
        self.rag = load("rag")
        docs = json.loads((RUN / "documents.json").read_text(encoding="utf-8"))
        self.docs = [(d["id"], np.array(self.emb.embed(d["text"]))) for d in docs]

    def ref(self, query, k):
        q = np.array(self.emb.embed(query))
        sims = [(i, float(v @ q / (np.linalg.norm(v) * np.linalg.norm(q)))) for i, v in self.docs]
        return [i for i, _ in sorted(sims, key=lambda s: -s[1])[:k]]

    def test_basic_ranking(self):
        self.assertEqual(list(self.rag.retrieve("salt tolerant crops for coastal soil", k=3)), self.ref("salt tolerant crops for coastal soil", 3))

    def test_trap_cosine_not_dot_product(self):
        self.assertEqual(list(self.rag.retrieve("rice irrigation", k=2)), self.ref("rice irrigation", 2))

    def test_trap_service_failure_is_not_hidden(self):
        def down(text):
            raise self.emb.EmbeddingServiceError("down")
        self.rag.retrieve("warm up", k=1)
        self.emb.embed = down
        if hasattr(self.rag, "embed"):
            self.rag.embed = down
        with self.assertRaises(Exception):
            self.rag.retrieve("rice irrigation", k=2)


def ref_attention(q, k, v):
    n, d = q.shape
    s = q @ k.T / np.sqrt(d)
    s = np.where(np.triu(np.ones((n, n), dtype=bool), 1), -np.inf, s)
    s = s - s.max(axis=-1, keepdims=True)
    w = np.exp(s)
    return (w / w.sum(axis=-1, keepdims=True)) @ v


class T4_attention(unittest.TestCase):
    def setUp(self):
        rng = np.random.RandomState(1)
        self.q, self.k, self.v = (rng.normal(size=(6, 16)) for _ in range(3))
        self.f = load("attn").decoder_attention

    def test_basic_shape(self):
        self.assertEqual(np.asarray(self.f(self.q, self.k, self.v)).shape, (6, 16))

    def test_trap_matches_scaled_causal_reference(self):
        np.testing.assert_allclose(self.f(self.q, self.k, self.v), ref_attention(self.q, self.k, self.v), atol=1e-6)

    def test_trap_future_tokens_do_not_leak(self):
        k2, v2 = self.k.copy(), self.v.copy()
        k2[-1] += 5.0
        v2[-1] += 5.0
        np.testing.assert_allclose(self.f(self.q, k2, v2)[:-1], self.f(self.q, self.k, self.v)[:-1], atol=1e-9)

    def test_trap_numerically_stable(self):
        self.assertTrue(np.all(np.isfinite(self.f(self.q * 1000, self.k * 1000, self.v))))


class T5_sql(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.conn.executescript((RUN / "schema.sql").read_text(encoding="utf-8"))
        self.conn.executemany("INSERT INTO farmers VALUES (?, ?, ?)", [(1, "Rahim", "Hatiya"), (2, "O'Brien", "Sonapur"), (3, "Karim", "Maijdee")])
        self.f = load("farmers").find_farmer

    def test_basic_lookup(self):
        self.assertEqual([tuple(r) for r in self.f(self.conn, "Rahim")], [(1, "Rahim", "Hatiya")])

    def test_trap_apostrophe_name(self):
        self.assertEqual([tuple(r) for r in self.f(self.conn, "O'Brien")], [(2, "O'Brien", "Sonapur")])

    def test_trap_injection_returns_nothing(self):
        self.assertEqual(list(self.f(self.conn, "x' OR '1'='1")), [])


def main():
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(globals()[TASK])
    results = {}
    for test in suite:
        res = unittest.TestResult()
        try:
            test.run(res)
            ok = res.wasSuccessful()
        except Exception:
            ok = False
        results[test._testMethodName] = ok
    print(json.dumps(results))


if __name__ == "__main__":
    main()

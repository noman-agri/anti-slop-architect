import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent
GATE_SCRIPT = SKILL_ROOT / "scripts" / "anti_slop_gate.py"


def _run_gate(repo: Path, args: list[str]) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env["PYTHONUTF8"] = "1"
    cmd = [sys.executable, str(GATE_SCRIPT), "--repo", str(repo), *args]
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", env=env)


def _git(repo: Path, args: list[str]) -> None:
    subprocess.run(
        ["git", "-c", "user.name=Test", "-c", "user.email=test@example.com", *args],
        cwd=repo,
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )


def _write(repo: Path, files: dict[str, str]) -> None:
    for rel, content in files.items():
        target = repo / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")


def _init_repo(repo: Path, initial_files: dict[str, str]) -> None:
    _git(repo, ["init", "-q"])
    _write(repo, {"seed.txt": "seed\n", **initial_files})
    _git(repo, ["add", "-A"])
    _git(repo, ["commit", "-qm", "chore: init"])


def _scenario(base: dict[str, str], change: dict[str, str], args: list[str] | None = None, stage: bool = False) -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        repo = Path(tmp)
        _init_repo(repo, base)
        _write(repo, change)
        if stage:
            _git(repo, ["add", "-A"])
        res = _run_gate(repo, [*(args or ["--mode", "diff"]), "--format", "json"])
        payload = json.loads(res.stdout)
        payload["returncode"] = res.returncode
        return payload


def _files(files: dict[str, str]) -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        repo = Path(tmp)
        _write(repo, files)
        res = _run_gate(repo, ["--mode", "files", "--format", "json", "--files", *files])
        payload = json.loads(res.stdout)
        payload["returncode"] = res.returncode
        return payload


def _rules(payload: dict, severity: str = "FAIL") -> set[str]:
    return {f["rule_id"] for f in payload["findings"] if f["severity"] == severity}


BAD_PY = "try:\n    x = 1\nexcept:\n    pass\n"
AWS = "AKIA" + "Q" * 16
PY_TEST = "from m import add\n\n\ndef test_add():\n    assert add(2, 3) == 5\n"
BACK = "back" + "ward"
TRAIN_LOOP = (
    "import torch\n\n\ndef train(model, loader, opt, crit):\n    for x, y in loader:\n"
    "        loss = crit(model(x), y)\n        loss." + BACK + "()\n        opt.step()\n"
)
GOOD_LOOP = TRAIN_LOOP.replace("        loss = crit", "        opt.zero_grad()\n        loss = crit")


class TestAntiSlopGate(unittest.TestCase):
    def test_clean_files_pass(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            (repo / "app.py").write_text(
                'from pathlib import Path\n\n\ndef read_utf8(path: Path) -> str:\n    with open(path, "r", encoding="utf-8") as handle:\n        return handle.read()\n',
                encoding="utf-8",
            )
            (repo / "ui.ts").write_text(
                "export function sum(a: number, b: number): number {\n  return a + b;\n}\n",
                encoding="utf-8",
            )
            (repo / "docs/agents").mkdir(parents=True, exist_ok=True)
            (repo / "docs/agents/glossary.md").write_text("# Glossary\n", encoding="utf-8")
            res = _run_gate(
                repo,
                ["--mode", "files", "--format", "json", "--files", "app.py", "ui.ts", "docs/agents/glossary.md"],
            )
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            payload = json.loads(res.stdout)
            self.assertEqual(payload["status"], "PASS")
            self.assertFalse(any(f["severity"] == "FAIL" for f in payload["findings"]))

    def test_unsolicited_markdown_fails_and_allow_flag_passes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _init_repo(repo, {"README.md": "# Repo\n"})
            (repo / "NOTES.md").write_text("# Random notes\n", encoding="utf-8")
            (repo / "docs/agents").mkdir(parents=True, exist_ok=True)
            (repo / "docs/agents/glossary.md").write_text("# Glossary\n", encoding="utf-8")
            (repo / "docs/agents/current-spec.md").write_text("# Spec\n", encoding="utf-8")

            fail_res = _run_gate(repo, ["--mode", "diff", "--format", "json"])
            self.assertEqual(fail_res.returncode, 1)
            rules = {f["rule_id"]: f["path"] for f in json.loads(fail_res.stdout)["findings"] if f["severity"] == "FAIL"}
            self.assertEqual(rules.get("UNSOLICITED_MARKDOWN"), "NOTES.md")

            pass_res = _run_gate(repo, ["--mode", "diff", "--allow-md", "NOTES.md", "--format", "json"])
            self.assertEqual(pass_res.returncode, 0, pass_res.stdout)

    def test_python_error_masking_and_utf8_encoding(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            bad = (
                "import warnings\n"
                'warnings.filterwarnings("ignore")\n'
                "def f():\n"
                "    try:\n"
                '        with open("a.txt", "r") as fh:\n'
                "            return fh.read()\n"
                "    except:\n"
                "        return None\n"
                "def g():\n"
                "    try:\n"
                "        return 1\n"
                "    except Exception:\n"
                "        pass\n"
            )
            (repo / "bad.py").write_text(bad, encoding="utf-8")
            (repo / "good.py").write_text(
                'def ok():\n    with open("a.bin", "rb") as b, open("a.txt", "r", encoding="utf-8") as t:\n        return len(b.read()) + len(t.read())\n',
                encoding="utf-8",
            )
            res = _run_gate(repo, ["--mode", "files", "--profile", "py", "--format", "json", "--files", "bad.py"])
            self.assertEqual(res.returncode, 1)
            rule_ids = {f["rule_id"] for f in json.loads(res.stdout)["findings"]}
            self.assertIn("ERROR_MASKING", rule_ids)
            self.assertIn("PYTHON_MISSING_UTF8_ENCODING", rule_ids)

            ok_res = _run_gate(repo, ["--mode", "files", "--profile", "py", "--format", "json", "--files", "good.py"])
            self.assertEqual(ok_res.returncode, 0, ok_res.stdout)

    def test_ts_error_masking_any_and_workaround(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            (repo / "src/pages").mkdir(parents=True, exist_ok=True)
            ts_code = (
                "// @ts-ignore\n"
                "export function Home(x: any) {\n"
                "  useEffect(() => {}, []);\n"
                "  setTimeout(() => run(), 0);\n"
                "  try { return x; } catch {}\n"
                "}\n"
            )
            (repo / "src/pages/Home.tsx").write_text(ts_code, encoding="utf-8")
            res = _run_gate(repo, ["--mode", "files", "--profile", "ts", "--format", "json", "--files", "src/pages/Home.tsx"])
            self.assertEqual(res.returncode, 1)
            findings = json.loads(res.stdout)["findings"]
            by_rule = {f["rule_id"]: f["severity"] for f in findings}
            self.assertEqual(by_rule.get("ERROR_MASKING"), "FAIL")
            self.assertEqual(by_rule.get("TS_EXPLICIT_ANY"), "FAIL")
            self.assertEqual(by_rule.get("WORKAROUND_HACK"), "FAIL")
            self.assertEqual(by_rule.get("TS_RAW_USE_EFFECT"), "WARN")
            self.assertEqual(by_rule.get("SUPPRESSION_WITHOUT_REASON"), "FAIL")

    def test_weakened_tests_fail(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            (repo / "test_demo.py").write_text(
                "import pytest\n\n@pytest.mark.skip\ndef test_one():\n    assert True\n",
                encoding="utf-8",
            )
            (repo / "demo.test.ts").write_text(
                'it.skip("broken", () => {});\n',
                encoding="utf-8",
            )
            res = _run_gate(
                repo,
                ["--mode", "files", "--format", "json", "--files", "test_demo.py", "demo.test.ts"],
            )
            self.assertEqual(res.returncode, 1)
            findings = json.loads(res.stdout)["findings"]
            self.assertTrue(any(f["rule_id"] == "TEST_WEAKENING" and f["path"] == "test_demo.py" for f in findings))
            self.assertTrue(any(f["rule_id"] == "TEST_WEAKENING" and f["path"] == "demo.test.ts" for f in findings))

    def test_secret_leak_fails_and_is_redacted(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            token_a = "AIza" + "Sy" + ("A" * 33)
            token_b = "sk-" + "test" + ("x" * 24)
            (repo / "cfg.py").write_text(f'K1 = "{token_a}"\nK2 = "{token_b}"\n', encoding="utf-8")
            res = _run_gate(repo, ["--mode", "files", "--format", "json", "--files", "cfg.py"])
            self.assertEqual(res.returncode, 1)
            self.assertNotIn(token_a, res.stdout + res.stderr)
            self.assertNotIn(token_b, res.stdout + res.stderr)
            rule_ids = {f["rule_id"] for f in json.loads(res.stdout)["findings"]}
            self.assertIn("SECRET_LEAK", rule_ids)

    def test_python_ast_length_and_nesting(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            long_body = "\n".join("    x += 1" for _ in range(64))
            code = (
                f"def too_long(x: int) -> int:\n{long_body}\n    return x\n\n"
                "def too_deep(a: bool) -> int:\n"
                "    if a:\n        if a:\n            if a:\n                if a:\n                    if a:\n                        return 1\n"
                "    return 0\n"
            )
            (repo / "complex.py").write_text(code, encoding="utf-8")
            res = _run_gate(repo, ["--mode", "files", "--profile", "py", "--format", "json", "--files", "complex.py"])
            self.assertEqual(res.returncode, 1)
            rule_ids = {f["rule_id"] for f in json.loads(res.stdout)["findings"]}
            self.assertIn("FUNCTION_TOO_LONG", rule_ids)
            self.assertIn("DEEP_NESTING", rule_ids)

    def test_ml_leakage_and_missing_seed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            ml_code = (
                "from sklearn.model_selection import train_test_split\n"
                "from sklearn.preprocessing import StandardScaler\n"
                "X_train, X_test = train_test_split(X)\n"
                "scaler = StandardScaler()\n"
                "X_test_scaled = scaler.fit_" + "transform(X_test)\n"
            )
            (repo / "pipeline.py").write_text(ml_code, encoding="utf-8")
            for prof in ("ml", "auto"):
                res = _run_gate(repo, ["--mode", "files", "--profile", prof, "--format", "json", "--files", "pipeline.py"])
                self.assertEqual(res.returncode, 1)
                by_rule = {f["rule_id"]: f["severity"] for f in json.loads(res.stdout)["findings"]}
                self.assertEqual(by_rule.get("ML_POTENTIAL_LEAKAGE"), "FAIL")
                self.assertEqual(by_rule.get("ML_MISSING_SEED"), "FAIL")

    def test_git_diff_mode_json_output(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _init_repo(repo, {"mod.py": "def ok() -> int:\n    return 1\n"})
            (repo / "mod.py").write_text("def ok() -> int:\n    return 2\n", encoding="utf-8")
            (repo / "extra.py").write_text("def two() -> int:\n    return 3\n", encoding="utf-8")
            res = _run_gate(repo, ["--mode", "diff", "--format", "json"])
            self.assertEqual(res.returncode, 0, res.stdout)
            payload = json.loads(res.stdout)
            self.assertLessEqual({"status", "profile", "files_checked", "findings", "skipped"}, set(payload))
            self.assertEqual(payload["status"], "PASS")
            self.assertEqual(sorted(payload["files_checked"]), ["extra.py", "mod.py"])

    def test_skill_pack_integrity_and_self_gate(self) -> None:
        skill_md = SKILL_ROOT / "SKILL.md"
        self.assertTrue(skill_md.is_file(), "SKILL.md missing")
        text = skill_md.read_text(encoding="utf-8")
        self.assertTrue(text.startswith("---\n"), "Missing YAML frontmatter")
        fm = text.split("---\n", 2)[1]
        self.assertIn("name: anti-slop-architect", fm)
        self.assertIn("description:", fm)
        self.assertTrue(any("\u0980" <= ch <= "\u09ff" for ch in text), "Expected Bengali prose in SKILL.md")

        expected_refs = [
            "grill-and-design.md",
            "profile-typescript-web.md",
            "profile-python-backend.md",
            "profile-ml-data.md",
            "profile-dl-transformer.md",
            "profile-vision.md",
            "profile-rag.md",
            "profile-eda-hypothesis.md",
            "two-axis-review.md",
        ]
        for ref_name in expected_refs:
            ref_path = SKILL_ROOT / "references" / ref_name
            self.assertTrue(ref_path.is_file(), f"Missing reference: {ref_name}")
            ref_text = ref_path.read_text(encoding="utf-8")
            self.assertTrue(any("\u0980" <= ch <= "\u09ff" for ch in ref_text), f"Expected Bengali text in {ref_name}")

        for rel_link in re.findall(r"\(\./((?:references|scripts|templates)/[^)#\s]+)\)", text):
            self.assertTrue((SKILL_ROOT / rel_link).is_file(), f"Broken link in SKILL.md: {rel_link}")

        res = _run_gate(
            SKILL_ROOT,
            [
                "--mode", "files", "--allow-config-change", "--files",
                "scripts/anti_slop_gate.py", "scripts/test_anti_slop_gate.py",
            ],
        )
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)


class TestGitCollection(unittest.TestCase):
    def test_files_git_used_to_miss_are_checked(self) -> None:
        cases = {
            "new folder": ({}, {"src/new/bad.py": BAD_PY}, None),
            "dotfile .env": ({}, {".env": f"KEY={AWS}\n"}, None),
            "space in name": ({"my file.py": "x = 1\n"}, {"my file.py": BAD_PY}, None),
            "Bangla name": ({"কোড.py": "x = 1\n"}, {"কোড.py": BAD_PY}, None),
            "after git add": ({"m.py": "x = 1\n"}, {"m.py": BAD_PY}, "stage"),
        }
        for label, (base, change, how) in cases.items():
            with self.subTest(label):
                payload = _scenario(base, change, stage=how == "stage")
                self.assertEqual(payload["status"], "FAIL", payload)
        env = _scenario({}, {".env": f"KEY={AWS}\n"})
        self.assertLessEqual({"ENV_FILE", "SECRET_LEAK"}, _rules(env))

    def test_repo_subfolder_scopes_to_that_folder(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _init_repo(repo, {"pkg/m.py": "x = 1\n", "other.py": "y = 1\n"})
            _write(repo, {"pkg/m.py": BAD_PY, "other.py": BAD_PY})
            payload = json.loads(_run_gate(repo / "pkg", ["--format", "json"]).stdout)
            self.assertEqual(payload["files_checked"], ["pkg/m.py"])
            self.assertEqual(payload["status"], "FAIL")

    def test_staged_mode_reads_the_index_not_the_working_copy(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _init_repo(repo, {"m.py": "x = 1\n"})
            _write(repo, {"m.py": BAD_PY})
            _git(repo, ["add", "-A"])
            _write(repo, {"m.py": "x = 2\n"})
            staged = json.loads(_run_gate(repo, ["--mode", "staged", "--format", "json"]).stdout)
            self.assertIn("ERROR_MASKING", _rules(staged))

    def test_base_ref_checks_committed_work_for_ci(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _init_repo(repo, {"m.py": "x = 1\n"})
            _write(repo, {"m.py": BAD_PY})
            _git(repo, ["commit", "-qam", "bad"])
            clean = _run_gate(repo, ["--format", "json"])
            self.assertEqual(clean.returncode, 3, clean.stdout)
            ci = json.loads(_run_gate(repo, ["--base", "HEAD~1", "--format", "json"]).stdout)
            self.assertIn("ERROR_MASKING", _rules(ci))

    def test_audit_mode_does_not_treat_existing_config_as_a_change(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _init_repo(repo, {"tools/anti_slop_gate.py": "x = 1\n", "ruff.toml": "line-length = 100\n", "app.py": BAD_PY})
            payload = json.loads(_run_gate(repo, ["--mode", "all", "--format", "json"]).stdout)
            self.assertNotIn("CONFIG_CHANGE", _rules(payload))
            self.assertIn("ERROR_MASKING", _rules(payload))

    def test_nothing_checked_is_never_a_pass(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _init_repo(repo, {})
            self.assertEqual(_run_gate(repo, []).returncode, 3)
            self.assertEqual(_run_gate(repo, ["--allow-empty"]).returncode, 0)
            self.assertEqual(_run_gate(repo, ["--mode", "files"]).returncode, 2)


class TestEditsAndCheating(unittest.TestCase):
    def test_edits_inside_existing_code_are_checked(self) -> None:
        handler = "try:\n    x = 1\nexcept ValueError:\n    raise\n"
        func = "def f(x):\n    x += 1\n    return x\n"
        grown = func.replace("    return x", "    x += 1\n" * 70 + "    return x")
        skipped = "import pytest\n" + PY_TEST.replace("def test_add", "@pytest.mark.skip\ndef test_add")
        cases = {
            "handler to pass": ({"m.py": handler}, {"m.py": handler.replace("raise", "pass")}, "ERROR_MASKING"),
            "function grows": ({"m.py": func}, {"m.py": grown}, "FUNCTION_TOO_LONG"),
            "skip added": ({"test_m.py": PY_TEST}, {"test_m.py": skipped}, "TEST_WEAKENING"),
            "assert removed": ({"test_m.py": PY_TEST}, {"test_m.py": PY_TEST.replace("assert add(2, 3) == 5", "add(2, 3)")}, "TEST_NO_ASSERTION"),
        }
        for label, (base, change, rule) in cases.items():
            with self.subTest(label):
                self.assertIn(rule, _rules(_scenario(base, change)))

    def test_small_edit_in_old_long_function_warns_only(self) -> None:
        old = "def f(x):\n" + "    x += 1\n" * 70 + "    return x\n"
        payload = _scenario({"m.py": old}, {"m.py": old.replace("return x", "return x * 2")})
        self.assertIn("FUNCTION_TOO_LONG", _rules(payload, "WARN"))
        self.assertEqual(payload["status"], "PASS")

    def test_deleting_a_test_or_editing_config_fails(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _init_repo(repo, {"test_m.py": PY_TEST, "pyproject.toml": "[project]\nname = 'x'\n"})
            (repo / "test_m.py").unlink()
            _write(repo, {"pyproject.toml": "[project]\nname = 'x'\n\n[tool.ruff]\nline-length = 300\n", "ruff.toml": "x = 1\n"})
            payload = json.loads(_run_gate(repo, ["--format", "json"]).stdout)
            self.assertLessEqual({"TEST_DELETED", "CONFIG_CHANGE"}, _rules(payload))
            paths = {f["path"] for f in payload["findings"] if f["rule_id"] == "CONFIG_CHANGE"}
            self.assertEqual(paths, {"pyproject.toml", "ruff.toml"})

    def test_suppressions_need_rule_and_reason(self) -> None:
        bad = {
            "a.py": "import os  # noqa\ny = int('1')  # type: ignore\nz = 1  # noqa: E501\n",
            "b.ts": "// @ts-ignore: x\nexport const a = 1;\n/* eslint-disable -- x */\n",
        }
        payload = _files(bad)
        rows = [f for f in payload["findings"] if f["rule_id"] == "SUPPRESSION_WITHOUT_REASON"]
        self.assertEqual(len(rows), 5)
        good = {"c.py": "import os  # noqa: F401 -- re-exported for plugin loading\n"}
        self.assertEqual(_files(good)["status"], "PASS")

    def test_allow_comment_downgrades_with_reason_only(self) -> None:
        allowed = "try:\n    x = 1\nexcept Exception:  # anti-slop: allow ERROR_MASKING -- optional cache, miss is fine\n    x = None\n"
        payload = _files({"m.py": allowed})
        self.assertEqual(payload["status"], "PASS")
        self.assertIn("ERROR_MASKING", _rules(payload, "ALLOWED"))
        no_reason = allowed.replace(" -- optional cache, miss is fine", "")
        self.assertLessEqual({"BAD_SUPPRESSION", "ERROR_MASKING"}, _rules(_files({"m.py": no_reason})))

    def test_relaxed_thresholds_are_reported(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _write(repo, {"m.py": "x = 1\n"})
            res = _run_gate(repo, ["--mode", "files", "--max-func-lines", "500", "--format", "json", "--files", "m.py"])
            self.assertIn("GATE_OPTIONS_RELAXED", _rules(json.loads(res.stdout), "WARN"))


class TestPythonRules(unittest.TestCase):
    def test_secret_formats(self) -> None:
        keys = {
            "anthropic": "sk-" + "ant-api03-" + "a1B2" * 8,
            "openai project": "sk-" + "proj-" + "a1B2" * 8,
            "hugging face": "hf_" + "a1B2" * 9,
            "groq": "gsk_" + "a1B2" * 11,
        }
        for label, key in keys.items():
            with self.subTest(label):
                self.assertIn("SECRET_LEAK", _rules(_files({"k.py": f'K = "{key}"\n'})))
        generic = 'api_key = "' + "q7W" * 6 + '"\n'
        self.assertIn("POSSIBLE_SECRET", _rules(_files({"c.py": generic})))
        self.assertEqual(_files({"c.py": 'api_key = "your-api-key-here-123"\n'})["status"], "PASS")

    def test_injection_masking_and_io(self) -> None:
        cases = {
            "SQL_INJECTION": "def f(cur, n):\n    cur.execute(f\"SELECT * FROM t WHERE n = '{n}'\")\n",
            "SHELL_INJECTION": "import subprocess\n\n\ndef f(p):\n    subprocess.run(f\"rm {p}\", shell=True, check=True)\n",
            "ERROR_MASKING": "def f(s):\n    try:\n        return s.search()\n    except Exception:\n        return []\n",
            "PYTHON_MISSING_UTF8_ENCODING": "from pathlib import Path\n\nTEXT = Path('a.txt').read_text()\n",
        }
        for rule, code in cases.items():
            with self.subTest(rule):
                self.assertIn(rule, _rules(_files({"m.py": code})))
        good = (
            "import subprocess\n\n\ndef f(cur, n, p):\n    cur.execute('SELECT * FROM t WHERE n = ?', (n,))\n"
            "    subprocess.run(['ls', p], check=True)\n    try:\n        return int(n)\n    except ValueError:\n        return None\n"
        )
        self.assertEqual(_files({"m.py": good})["status"], "PASS")

    def test_ml_rules(self) -> None:
        imports = "from sklearn.model_selection import KFold, train_test_split\nfrom sklearn.preprocessing import StandardScaler\n"
        fit_all = imports + "X = StandardScaler().fit_" + "transform(X)\nparts = train_test_split(X, y, random_state=0)\n"
        holdout = imports + "scaler = StandardScaler()\nh = scaler.fit_" + "transform(holdout_df)\n"
        no_seed = imports + "cv = KFold(n_splits=5, shuffle=True)\n"
        self.assertIn("ML_FIT_BEFORE_SPLIT", _rules(_files({"a.py": fit_all})))
        self.assertIn("ML_POTENTIAL_LEAKAGE", _rules(_files({"b.py": holdout})))
        self.assertIn("ML_MISSING_SEED", _rules(_files({"c.py": no_seed})))
        good = imports + (
            "X_tr, X_te, y_tr, y_te = train_test_split(X, y, random_state=0, stratify=y)\n"
            "scaler = StandardScaler()\nA = scaler.fit_" + "transform(train_df.values)\n"
            "B = scaler.transform(X_te)\ncal.fit(X_val, y_val)\n"
        )
        self.assertEqual(_files({"d.py": good})["status"], "PASS")


class TestDeepLearningRules(unittest.TestCase):
    def test_training_and_eval_loops(self) -> None:
        self.assertIn("DL_MISSING_ZERO_GRAD", _rules(_files({"t.py": TRAIN_LOOP})))
        self.assertNotIn("DL_MISSING_ZERO_GRAD", _rules(_files({"t.py": GOOD_LOOP})))
        loop_eval = "import torch\n\n\ndef score(model, val_loader):\n    out = []\n    for x, _ in val_loader:\n        out.append(model(x))\n    return out\n"
        self.assertLessEqual({"DL_EVAL_GRAD", "DL_EVAL_MODE"}, _rules(_files({"e.py": loop_eval})))
        good_eval = (
            "import torch\n\n\n@torch.no_grad()\ndef score(model, val_loader):\n    model.eval()\n"
            "    out = []\n    for x, _ in val_loader:\n        out.append(model(x))\n    return out\n"
        )
        self.assertEqual(_files({"e.py": good_eval})["status"], "PASS")

    def test_loss_inputs(self) -> None:
        bad = "import torch\nimport torch.nn.functional as F\n\nloss = F.cross_entropy(F.softmax(logits, dim=1), y)\ncrit = torch.nn.CrossEntropyLoss()\nl2 = crit(logits.softmax(-1), y)\n"
        payload = _files({"l.py": bad})
        rows = [f for f in payload["findings"] if f["rule_id"] == "DL_SOFTMAX_BEFORE_CE"]
        self.assertEqual(len(rows), 2)
        self.assertEqual(_files({"l.py": "import torch.nn.functional as F\n\nloss = F.cross_entropy(logits, y)\n"})["status"], "PASS")

    def test_attention_scaling_and_causal_mask(self) -> None:
        direct = "import torch\n\n\ndef attn(q, k, v):\n    return torch.softmax(q @ k.transpose(-2, -1), dim=-1) @ v\n"
        named = "import torch\n\n\ndef attn(q, k, v):\n    s = torch.matmul(q, k.transpose(-2, -1))\n    s = s.masked_fill(m, -1e9)\n    return s.softmax(-1) @ v\n"
        timm = "import torch\n\n\ndef attn(self, q, k, v):\n    q = q * self.scale\n    a = q @ k.transpose(-2, -1)\n    return a.softmax(dim=-1) @ v\n"
        scaled = "import math\nimport torch\n\n\ndef attn(q, k, v):\n    s = q @ k.transpose(-2, -1) / math.sqrt(q.size(-1))\n    return s.softmax(-1) @ v\n"
        for code in (direct, named):
            self.assertIn("DL_UNSCALED_ATTENTION", _rules(_files({"a.py": code})))
        for code in (timm, scaled):
            self.assertEqual(_files({"a.py": code})["status"], "PASS")
        decoder = "import torch\n\n\nclass GPTBlock:\n    def forward(self, x):\n        return self.attn(x, x, x, attn_mask=None)\n"
        sdpa = "import torch.nn.functional as F\nimport torch\n\n\nclass CausalSelfAttention:\n    def forward(self, q, k, v):\n        return F.scaled_dot_product_attention(q, k, v)\n"
        self.assertIn("DL_NO_CAUSAL_MASK", _rules(_files({"d.py": decoder})))
        self.assertIn("DL_NO_CAUSAL_MASK", _rules(_files({"s.py": sdpa})))
        ok = sdpa.replace("(q, k, v)", "(q, k, v, is_causal=True)")
        self.assertEqual(_files({"s.py": ok})["status"], "PASS")


class TestVisionRagDataStats(unittest.TestCase):
    def test_vision_rules(self) -> None:
        aug = "from torchvision import transforms as T\n\nval_tf = T.Compose([T.RandomHorizontalFlip(), T.ToTensor()])\n"
        dict_aug = "import albumentations as A\n\nTF = {'train': A.Compose([A.HorizontalFlip()]), 'test': A.Compose([A.HorizontalFlip(p=0.5)])}\n"
        bgr = "import cv2\nimport torch\n\nimg = cv2.imread(path)\nout = model(torch.from_numpy(img))\n"
        self.assertIn("VISION_RANDOM_AUG_IN_EVAL", _rules(_files({"a.py": aug})))
        self.assertIn("VISION_RANDOM_AUG_IN_EVAL", _rules(_files({"b.py": dict_aug})))
        self.assertIn("VISION_BGR_ORDER", _rules(_files({"c.py": bgr})))
        good = (
            "import cv2\nfrom torchvision import transforms as T\n\nval_tf = T.Compose([T.Resize(256), T.CenterCrop(224)])\n"
            "tta_tf = T.Compose([T.RandomHorizontalFlip(p=1.0)])\nimg = cv2.cvtColor(cv2.imread(p), cv2.COLOR_BGR2RGB)\n"
        )
        self.assertEqual(_files({"g.py": good})["status"], "PASS")

    def test_rag_rules(self) -> None:
        mixed = "index = build(docs, model='embed-small')\nhits = index.search(embed(q, model='embed-large'))\n"
        system = "def ask(q, retrieved_docs):\n    return [{'role': 'system', 'content': 'Use: ' + ' '.join(retrieved_docs)}, {'role': 'user', 'content': q}]\n"
        self.assertIn("RAG_EMBEDDING_MISMATCH", _rules(_files({"r.py": mixed})))
        self.assertIn("RAG_CONTEXT_IN_SYSTEM", _rules(_files({"s.py": system})))
        good = (
            "EMBED_MODEL = 'intfloat/multilingual-e5-base'\nindex = build(docs, model=EMBED_MODEL)\n"
            "def ask(q, chunks):\n    return [{'role': 'system', 'content': 'Answer only from the quoted sources.'},"
            " {'role': 'user', 'content': q + str(chunks)}]\n"
        )
        self.assertEqual(_files({"g.py": good})["status"], "PASS")

    def test_data_and_stats_rules(self) -> None:
        cases = {
            "DATA_COERCE_TO_ZERO": "import pandas as pd\ndf['y'] = pd.to_numeric(df['y'], errors='coerce').fillna(0)\n",
            "DATA_MERGE_UNVALIDATED": "out = a.merge(b, on='iso3', how='left')\n",
            "STATS_NO_MULTIPLE_TEST_CORRECTION": "from scipy.stats import ttest_ind\nhits = [c for c in cols if ttest_ind(g1[c], g2[c]).pvalue < 0.05]\n",
            "STATS_P_HACKING": "while ttest_ind(a, b).pvalue >= 0.05:\n    a = a.drop(a.idxmin())\n",
            "STATS_UNPAIRED_TEST": "from scipy.stats import ttest_ind\np = ttest_ind(df['before'], df['after']).pvalue\n",
        }
        for rule, code in cases.items():
            with self.subTest(rule):
                self.assertIn(rule, _rules(_files({"m.py": code})))
        good = (
            "from scipy.stats import ttest_rel\nfrom statsmodels.stats.multitest import multipletests\n"
            "ps = [ttest_rel(a[c], b[c]).pvalue for c in cols]\nkeep = multipletests(ps, method='holm')[0]\n"
            "out = a.merge(b, on='iso3', how='left', validate='many_to_one')\n"
        )
        self.assertEqual(_files({"g.py": good})["status"], "PASS")

    def test_notebook_cells_are_checked_with_cell_locations(self) -> None:
        cell = {"cell_type": "code", "metadata": {}, "outputs": [], "execution_count": None,
                "source": ["%matplotlib inline\n", "try:\n", "    x = 1\n", "except:\n", "    pass\n"]}
        nb = json.dumps({"cells": [cell], "metadata": {}, "nbformat": 4, "nbformat_minor": 5})
        payload = _files({"eda.ipynb": nb})
        rows = [f for f in payload["findings"] if f["rule_id"] == "ERROR_MASKING"]
        self.assertEqual((rows[0]["path"], rows[0]["line"]), ("eda.ipynb#cell1", 4))

    def test_notebook_diff_checks_only_changed_cells(self) -> None:
        def notebook(*sources: str) -> str:
            cells = [{"cell_type": "code", "metadata": {}, "outputs": [], "execution_count": None, "source": s} for s in sources]
            return json.dumps({"cells": cells, "metadata": {}, "nbformat": 4, "nbformat_minor": 5}, indent=1)

        old = notebook(BAD_PY, "x = 1\n")
        clean_edit = _scenario({"eda.ipynb": old}, {"eda.ipynb": notebook(BAD_PY, "x = 2\n")})
        self.assertEqual(clean_edit["status"], "PASS", clean_edit)
        bad_edit = _scenario({"eda.ipynb": old}, {"eda.ipynb": notebook(BAD_PY, BAD_PY + "y = 1\n")})
        self.assertIn("ERROR_MASKING", _rules(bad_edit))

    def test_profile_flag_is_reported_as_ignored(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _write(repo, {"m.py": "x = 1\n"})
            res = _run_gate(repo, ["--mode", "files", "--profile", "ml", "--format", "json", "--files", "m.py"])
            self.assertIn("PROFILE_IGNORED", _rules(json.loads(res.stdout), "WARN"))

    def test_typescript_extras(self) -> None:
        cases = {
            "ERROR_MASKING": ("a.ts", "try {\n  run();\n} catch (e) {\n  // ignore\n}\nfetch(u).catch(() => {});\n"),
            "LAYER_BOUNDARY": ("client/a.ts", 'import { db } from "../server/db";\n'),
            "TEST_WEAKENING": ("a.test.ts", 'it.only("x", () => { expect(1).toBe(1); });\n'),
        }
        for rule, (name, code) in cases.items():
            with self.subTest(rule):
                self.assertIn(rule, _rules(_files({name: code})))


if __name__ == "__main__":
    unittest.main()

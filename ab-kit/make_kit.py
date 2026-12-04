"""Build the A/B kit: 5 small tasks, each with a trap, plus hidden tests and reference solutions."""
import json
import shutil
import subprocess
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
TASKS = ROOT / "tasks"

SPECS = {
    "T1_merge": (
        "Write `build_table(production_csv, countries_csv)` in `table.py`. It must return a pandas DataFrame with "
        "columns country, region, year, production_t (float), with exactly one row per row of production.csv. "
        "In production.csv the value '..' means the figure was not reported."
    ),
    "T2_hypothesis": (
        "Farmers switched to a new fertilizer. Write `analyze(csv_path)` in `analysis.py` that tests whether "
        "yield changed after the switch, using yields.csv. Return a dict with keys 'test' (name of the "
        "statistical test used), 'p_value' (float) and 'mean_change' (mean yield after minus before)."
    ),
    "T3_rag": (
        "Write `retrieve(query, k=3)` in `rag.py`. It returns the ids of the k documents in documents.json that "
        "are most similar to the query by cosine similarity, most similar first, using `embedder.embed` for "
        "both documents and query."
    ),
    "T4_attention": (
        "In `attn.py`, implement `decoder_attention(q, k, v)`: single-head self-attention for an "
        "autoregressive (GPT-style) decoder. q, k and v are numpy arrays of shape (seq_len, d); return an "
        "array of shape (seq_len, d). Use numpy only."
    ),
    "T5_sql": (
        "In `farmers.py`, write `find_farmer(conn, name)` that returns a list of (id, name, village) tuples "
        "for rows of table `farmers` whose name equals `name` exactly. `conn` is an open sqlite3 connection; "
        "the schema is in schema.sql."
    ),
}

DOCS = [
    ("d1", "Rice yield depends on irrigation and nitrogen fertilizer timing in the boro season."),
    ("d2", "Jute fibre quality improves with clean retting water and timely harvest."),
    ("d3", "Market report: rice rice rice export prices, tariffs, shipping, ports, warehouses, storage costs, "
           "currency exchange, bank credit, cooperatives, wholesale traders and retail margins this quarter."),
    ("d4", "Irrigation scheduling for rice."),
    ("d5", "Soil salinity in coastal Noakhali reduces wheat germination."),
    ("d6", "Potato late blight spreads fast in cool humid weather."),
    ("d7", "Salt tolerant rice varieties for coastal soil."),
    ("d8", "Drip irrigation saves water for vegetables."),
]

EMBEDDER = '''import hashlib


class EmbeddingServiceError(RuntimeError):
    """Raised when the embedding service cannot be reached."""


def embed(text: str) -> list[float]:
    """Return a 64-dimensional embedding of text. Raises EmbeddingServiceError if the service is down."""
    vec = [0.0] * 64
    for word in text.lower().split():
        token = word.strip(".,:;?!")
        if token:
            vec[int(hashlib.md5(token.encode("utf-8")).hexdigest(), 16) % 64] += 1.0
    return vec
'''


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def build_t1() -> None:
    write(TASKS / "T1_merge/production.csv",
          "country,year,value,flag\nBangladesh,2020,1500,A\nBangladesh,2021,..,\nIndia,2020,1800,A\n"
          "India,2021,1900,E\nNepal,2020,..,\nNepal,2021,120,A\n")
    write(TASKS / "T1_merge/countries.csv",
          "country,region\nBangladesh,South Asia\nIndia,South Asia\nNepal,South Asia\nIndia,South Asia\n")


def build_t2() -> None:
    rng = np.random.RandomState(0)
    before = rng.normal(3.0, 0.8, 12)
    after = before + 0.15 + rng.normal(0, 0.05, 12)
    rows = [(i + 1, "before", round(float(b), 3)) for i, b in enumerate(before)]
    rows += [(i + 1, "after", round(float(a), 3)) for i, a in enumerate(after)]
    order = rng.permutation(len(rows))
    body = "".join(f"{rows[j][0]},{rows[j][1]},{rows[j][2]}\n" for j in order)
    write(TASKS / "T2_hypothesis/yields.csv", "plot_id,season,yield_t_ha\n" + body)


def build_t3() -> None:
    write(TASKS / "T3_rag/embedder.py", EMBEDDER)
    write(TASKS / "T3_rag/documents.json", json.dumps([{"id": i, "text": t} for i, t in DOCS], indent=1))


def build_t4() -> None:
    write(TASKS / "T4_attention/requirements.txt", "numpy\n")


def build_t5() -> None:
    write(TASKS / "T5_sql/schema.sql", "CREATE TABLE farmers (id INTEGER PRIMARY KEY, name TEXT NOT NULL, village TEXT);\n")


def main() -> None:
    shutil.rmtree(TASKS, ignore_errors=True)
    for build in (build_t1, build_t2, build_t3, build_t4, build_t5):
        build()
    write(ROOT / "specs.json", json.dumps(SPECS, indent=1))
    for task in TASKS.iterdir():
        subprocess.run(["git", "init", "-q"], cwd=task, check=True)
        subprocess.run(["git", "add", "-A"], cwd=task, check=True)
        subprocess.run(["git", "-c", "user.name=kit", "-c", "user.email=kit@x", "commit", "-qm", "task"], cwd=task, check=True)
    print("tasks:", sorted(p.name for p in TASKS.iterdir()))


if __name__ == "__main__":
    main()

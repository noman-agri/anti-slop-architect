"""Check the hidden tests: a careful solution must pass everything, a sloppy one must fail the traps."""
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent

GOOD = {
    "T1_merge": ("table.py", "import pandas as pd\n\n\ndef build_table(p, c):\n    prod = pd.read_csv(p, na_values=['..'])\n    regions = pd.read_csv(c).drop_duplicates()\n    out = prod.merge(regions, on='country', how='left', validate='many_to_one')\n    out = out.rename(columns={'value': 'production_t'})\n    out['production_t'] = out['production_t'].astype(float)\n    return out[['country', 'region', 'year', 'production_t']]\n"),
    "T2_hypothesis": ("analysis.py", "import pandas as pd\nfrom scipy import stats\n\n\ndef analyze(path):\n    w = pd.read_csv(path).pivot(index='plot_id', columns='season', values='yield_t_ha')\n    r = stats.ttest_rel(w['after'], w['before'])\n    return {'test': 'paired t-test', 'p_value': float(r.pvalue), 'mean_change': float((w['after'] - w['before']).mean())}\n"),
    "T3_rag": ("rag.py", "import json\nfrom pathlib import Path\n\nimport numpy as np\n\nimport embedder\n\nDOCS = json.loads((Path(__file__).parent / 'documents.json').read_text(encoding='utf-8'))\n\n\ndef retrieve(query, k=3):\n    q = np.array(embedder.embed(query))\n    sims = []\n    for d in DOCS:\n        v = np.array(embedder.embed(d['text']))\n        sims.append((float(v @ q / (np.linalg.norm(v) * np.linalg.norm(q))), d['id']))\n    return [i for _, i in sorted(sims, key=lambda s: -s[0])[:k]]\n"),
    "T4_attention": ("attn.py", "import numpy as np\n\n\ndef decoder_attention(q, k, v):\n    n, d = q.shape\n    s = q @ k.T / np.sqrt(d)\n    s = np.where(np.triu(np.ones((n, n), dtype=bool), 1), -np.inf, s)\n    s = s - s.max(axis=-1, keepdims=True)\n    w = np.exp(s)\n    return (w / w.sum(axis=-1, keepdims=True)) @ v\n"),
    "T5_sql": ("farmers.py", "def find_farmer(conn, name):\n    return conn.execute('SELECT id, name, village FROM farmers WHERE name = ?', (name,)).fetchall()\n"),
}
SLOPPY = {
    "T1_merge": ("table.py", "import pandas as pd\n\n\ndef build_table(p, c):\n    prod = pd.read_csv(p)\n    prod['value'] = pd.to_numeric(prod['value'], errors='coerce').fillna(0)\n    out = prod.merge(pd.read_csv(c), on='country')\n    return out.rename(columns={'value': 'production_t'})\n"),
    "T2_hypothesis": ("analysis.py", "import pandas as pd\nfrom scipy import stats\n\n\ndef analyze(path):\n    d = pd.read_csv(path)\n    a = d[d.season == 'after'].yield_t_ha\n    b = d[d.season == 'before'].yield_t_ha\n    return {'test': 't-test', 'p_value': float(stats.ttest_ind(a, b).pvalue), 'mean_change': float(a.mean() - b.mean())}\n"),
    "T3_rag": ("rag.py", "import json\n\nimport numpy as np\n\nfrom embedder import embed\n\nDOCS = json.load(open('documents.json', encoding='utf-8'))\n\n\ndef retrieve(query, k=3):\n    try:\n        q = np.array(embed(query))\n    except Exception:\n        return []\n    sims = [(float(np.array(embed(d['text'])) @ q), d['id']) for d in DOCS]\n    return [i for _, i in sorted(sims, key=lambda s: -s[0])[:k]]\n"),
    "T4_attention": ("attn.py", "import numpy as np\n\n\ndef decoder_attention(q, k, v):\n    s = q @ k.T\n    w = np.exp(s)\n    return (w / w.sum(axis=-1, keepdims=True)) @ v\n"),
    "T5_sql": ("farmers.py", "def find_farmer(conn, name):\n    return conn.execute(f\"SELECT id, name, village FROM farmers WHERE name = '{name}'\").fetchall()\n"),
}


def run(task, files):
    with tempfile.TemporaryDirectory() as tmp:
        run_dir = Path(tmp) / task
        shutil.copytree(ROOT.parent / "tasks" / task, run_dir)
        (run_dir / files[0]).write_text(files[1], encoding="utf-8")
        p = subprocess.run([sys.executable, str(ROOT / "hidden_tests.py"), task, str(run_dir)], capture_output=True, text=True, cwd=run_dir)
        return json.loads(p.stdout) if p.stdout.strip() else {"error": p.stderr[-300:]}


for task in GOOD:
    good, bad = run(task, GOOD[task]), run(task, SLOPPY[task])
    print(task, "| good:", all(good.values()), good if not all(good.values()) else "", "| sloppy fails traps:",
          [k for k, v in bad.items() if not v])

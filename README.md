# anti-slop-architect

> [!WARNING]
> **সতর্কতা (High Token Usage):** এই পূর্ণ স্কিলটি ব্যবহার করলে অনেক বেশি টোকেন খরচ হয়, তবে বড় বা জটিল কোডবেসে এটি ভালো কাজ করার সম্ভাবনা আছে। আপনারা এটি ব্যবহার করে দেখতে পারেন—অথবা পুরো স্কিল না নিয়ে আপনার প্রয়োজন অনুযায়ী নির্দিষ্ট অংশ (যেমন শুধু `scripts/anti_slop_gate.py` বা কোনো একটি প্রোফাইল) বেছে ব্যবহার করতে পারেন।
>
> **Notice:** Running the full `anti-slop-architect` skill consumes significantly more tokens and turns, though it has the potential to improve code quality on larger/multi-file codebases. Feel free to test it or cherry-pick only the pieces you need (for example, `scripts/anti_slop_gate.py` alone adds near-zero overhead).

An agentic coding skill, zero-dependency Python verification gate (`scripts/anti_slop_gate.py`), hook/CI templates, and a 3-group A/B/C benchmark (`ab-kit/`) built around Matt Pocock's software fundamentals, Dex Horthy's 12 software-factory practices, and Lauren Tan's verification-first trust pyramid.

---

## Claude Haiku A/B/C Benchmark (`ab-kit/`)

Five self-contained tasks with hidden correctness/safety traps (`T1_merge`, `T2_hypothesis`, `T3_rag`, `T4_attention`, `T5_sql`) were tested across three setups (results recorded in `ab-kit/results_scores_claude_haiku.json` and `ab-kit/results_usage_claude_haiku.tsv`):

| Setup | Hidden Tests | Traps Caught | Gate FAILs | Files Touched (`.md`) | TSV Col 3 Total (Avg) | TSV Col 4 Total (Avg) | TSV Col 5 Total (Avg) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Group A** (Baseline) | `15/15` | `10/10` | `0` | `11` (`0`) | `353,261` (`70,652`) | `21` (`4.2`) | `71,028` (`14,206`) |
| **Group B** (`anti_slop_gate.py` only) | `15/15` | `10/10` | `0` | `11` (`0`) | `353,557` (`70,711`) | `20` (`4.0`) | `69,305` (`13,861`) |
| **Group C** (Full `anti-slop-architect`) | `15/15` | `10/10` | `0` | `21` (`4`) | `465,850` (`93,170`) | `60` (`12.0`) | `242,122` (`48,424`) |

- **Takeaway:** On small single-file tasks, Group C added ~31.9% (Col 3) / ~2.9× (Col 4) / ~3.4× (Col 5) overhead without beating the baseline ceiling, while **Group B (gate-only)** enforced all static/safety checks at near-zero overhead. Cherry-pick `scripts/anti_slop_gate.py` or specific `references/` profiles when you want lightweight enforcement without full interview/spec cycles.

---

## Repository Structure

- [`SKILL.md`](./SKILL.md) — Full Bengali workflow instructions (Phases 0–5: Grill-Me, Spec/Slices, TDD, Backpressure, Machine Review).
- [`scripts/anti_slop_gate.py`](./scripts/anti_slop_gate.py) — Zero-dependency Python 3.9+ deterministic verifier (stdlib only, 35 unit tests in [`scripts/test_anti_slop_gate.py`](./scripts/test_anti_slop_gate.py)). Checks secrets, `.env`, error masking, suppressed lint/type hints, test weakening/deletion, config tampering, layer boundaries, ML/DL/Vision/RAG/data/stats pitfalls, and `.ipynb` code cells.
- [`references/`](./references/) — Modular checklists and domain profiles:
  - `grill-and-design.md`, `two-axis-review.md`
  - `profile-typescript-web.md`, `profile-python-backend.md`, `profile-ml-data.md`, `profile-dl-transformer.md`, `profile-vision.md`, `profile-rag.md`, `profile-eda-hypothesis.md`
- [`templates/`](./templates/) — Ready-to-use `git-pre-commit.sh`, `pre-commit-config.yaml`, and `github-actions-anti-slop.yml`.
- [`ab-kit/`](./ab-kit/) — Reproducible A/B/C task suite, hidden tests, scorer (`score.py`), and recorded Claude Haiku outputs.

---

## Quick Start (Cherry-Pick vs. Full Skill)

### Option 1: Lightweight — Gate Only (Recommended for low token overhead)
Copy `scripts/anti_slop_gate.py` into your project (e.g., `tools/anti_slop_gate.py`) and run against staged/uncommitted changes:

```bash
python tools/anti_slop_gate.py --repo . --mode diff
```

Run its unit tests:

```bash
python -m unittest discover -s scripts -p "test_*.py" -v
```

### Option 2: Full Skill
Copy this folder into your agent's skills directory (for example `~/.gemini/config/skills/anti-slop-architect/`, `.claude/skills/anti-slop-architect/`, or `.agents/skills/anti-slop-architect/`).

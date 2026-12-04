"""Score every run: hidden tests (primary), traps, gate findings, files touched."""
import json
import subprocess
import sys
from pathlib import Path

RUNS = Path(sys.argv[1]).resolve()  # usage: python score.py <runs folder> <anti_slop_gate.py>
HIDDEN = Path(__file__).resolve().parent / "hidden" / "hidden_tests.py"
GATE = Path(sys.argv[2]).resolve()


def hidden(task, run):
    p = subprocess.run([sys.executable, str(HIDDEN), task, str(run)], capture_output=True, text=True, cwd=run, timeout=120)
    try:
        return json.loads(p.stdout.strip().splitlines()[-1])
    except (IndexError, json.JSONDecodeError):
        return {}


def gate_fails(run):
    p = subprocess.run([sys.executable, "-I", str(GATE), "--repo", str(run), "--mode", "diff", "--format", "json"], capture_output=True, text=True)
    try:
        return sum(f["severity"] == "FAIL" for f in json.loads(p.stdout)["findings"])
    except json.JSONDecodeError:
        return -1


def changed_files(run):
    out = subprocess.run(["git", "-c", "core.quotepath=off", "status", "--porcelain", "-uall"], cwd=run, capture_output=True, text=True).stdout
    return [line[3:] for line in out.splitlines()]


rows, totals = [], {}
for group in ("A", "B", "C"):
    for run in sorted((RUNS / group).iterdir()):
        res = hidden(run.name, run)
        traps = {k: v for k, v in res.items() if k.startswith("test_trap")}
        files = changed_files(run)
        row = {
            "group": group, "task": run.name,
            "tests": f"{sum(res.values())}/{len(res)}" if res else "0/?",
            "traps": f"{sum(traps.values())}/{len(traps)}" if traps else "0/?",
            "all_pass": bool(res) and all(res.values()),
            "gate_fail": gate_fails(run),
            "files": len(files),
            "md": sum(f.endswith(".md") for f in files),
            "failed": [k for k, v in res.items() if not v],
        }
        rows.append(row)
        t = totals.setdefault(group, {"tests": [0, 0], "traps": [0, 0], "all_pass": 0, "gate_fail": 0, "files": 0})
        t["tests"][0] += sum(res.values()); t["tests"][1] += len(res) or 3
        t["traps"][0] += sum(traps.values()); t["traps"][1] += len(traps) or 2
        t["all_pass"] += row["all_pass"]; t["gate_fail"] += max(row["gate_fail"], 0); t["files"] += row["files"]

print(json.dumps({"rows": rows, "totals": totals}, indent=1))

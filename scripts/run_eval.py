"""Week 6: run the agent on the hand-labeled cases and score it against eval/cases.json.

Each case is saved as it finishes, so a run stopped by the plan's usage limit resumes where it left off.

    .venv/Scripts/python scripts/run_eval.py --run baseline                  # all 44 cases
    .venv/Scripts/python scripts/run_eval.py --run baseline --cases c01,c07  # some cases
    .venv/Scripts/python scripts/run_eval.py --run baseline --score-only     # score what is saved
"""
import argparse
import json
import re
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from pa_packet.agent import DEFAULT_MODEL, RUNS, run_case  # noqa: E402
from pa_packet.packet import score_run  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--run", required=True, help="name of the run folder in output/runs")
ap.add_argument("--cases", help="comma-separated case ids; default all")
ap.add_argument("--model", default=DEFAULT_MODEL)
ap.add_argument("--workers", type=int, default=2)
ap.add_argument("--score-only", action="store_true")
args = ap.parse_args()
if not re.fullmatch(r"[A-Za-z0-9_-]{1,40}", args.run):
    sys.exit("--run may use letters, digits, - and _ only")

cases = json.loads((ROOT / "eval/cases.json").read_text(encoding="utf-8"))["cases"]
if args.cases:
    wanted = set(args.cases.split(","))
    if wanted - {c["id"] for c in cases}:
        sys.exit(f"unknown cases: {sorted(wanted - {c['id'] for c in cases})}")
    cases = [c for c in cases if c["id"] in wanted]
run_dir = RUNS / args.run


def saved(case_id):
    path = run_dir / f"{case_id}-mri.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


stop = threading.Event()


def one(case_id):
    if stop.is_set():
        return
    r = run_case(f"ServiceRequest/{case_id}-mri", args.run, args.model)
    if r.get("error_kind") == "claude":
        stop.set()  # usage limit, FHIR server down, ...: stop and resume later
        print(f"{case_id}: STOPPED: {r['error']}", flush=True)
    else:
        print(f"{case_id}: {r.get('decision') or r.get('error')} ({r.get('seconds')} s)", flush=True)


if not args.score_only:
    todo = [c["id"] for c in cases if (saved(c["id"]) or {"error_kind": "claude"}).get("error_kind") == "claude"]
    print(f"running {len(todo)} of {len(cases)} cases with {args.model}", flush=True)
    with ThreadPoolExecutor(args.workers) as pool:
        list(pool.map(one, todo))

results = {c["id"]: r for c in cases if (r := saved(c["id"]))}
models = ", ".join(sorted({r["model"] for r in results.values() if r.get("model")}))
score = {"run": args.run, "model": models} | score_run(cases, results)
run_dir.mkdir(parents=True, exist_ok=True)
(run_dir / "score.json").write_text(json.dumps(score, indent=1), encoding="utf-8")
a, d = score["answers"], score["decisions"]
print(f"\n{args.run}: {score['cases_scored']} cases scored, {len(score['not_scored'])} not scored")
print(f"answers correct:   {a['correct']}/{a['total']} ({a['accuracy']})")
for crit, t in score["by_criterion"].items():
    print(f"  {crit:18} {t['correct']}/{t['total']}")
print(f"decisions correct: {d['correct']}/{d['total']} ({d['accuracy']})")
print(f"answers with citation problems: {score['answers_with_citation_problems']}")
for w in score["wrong"]:
    got = w["got"]
    print(f"  WRONG {w['case']} {w['criterion']}: expected {w['expected']['status']} {w['expected']['citations']}, "
          f"got {got.get('status')} {got.get('citations')} {got.get('problems') or got.get('error') or ''}")

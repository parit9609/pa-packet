"""Week 6: run the agent on the hand-labeled test cases and score it. The same run can be started in the app.

Test cases: those in eval/cases.json plus any marked in the app. Each case is saved as it finishes, so a run
stopped by the plan's usage limit resumes where it left off.

    .venv/Scripts/python scripts/run_eval.py --run baseline                  # every test case
    .venv/Scripts/python scripts/run_eval.py --run baseline --cases c01,c07  # some cases
    .venv/Scripts/python scripts/run_eval.py --run baseline --cases file     # the 69 in eval/cases.json
    .venv/Scripts/python scripts/run_eval.py --run local --model ollama:qwen2.5:7b --workers 1 --cases file
    .venv/Scripts/python scripts/run_eval.py --run baseline --score-only     # score what is saved
"""
import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from pa_packet import evaluation  # noqa: E402
from pa_packet.agent import DEFAULT_MODEL  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--run", required=True, help="name of the run: its answers and score are saved under it")
ap.add_argument("--cases", help="comma-separated case ids, or file for those in eval/cases.json; default all")
ap.add_argument("--model", default=DEFAULT_MODEL)
ap.add_argument("--workers", type=int, default=2)
ap.add_argument("--score-only", action="store_true")
args = ap.parse_args()
if not re.fullmatch(r"[A-Za-z0-9_-]{1,40}", args.run):
    sys.exit("--run may use letters, digits, - and _ only")

cases = evaluation.all_cases()
if args.cases == "file":
    cases = evaluation.file_cases()
elif args.cases:
    wanted = set(args.cases.split(","))
    if wanted - {c["id"] for c in cases}:
        sys.exit(f"unknown cases: {sorted(wanted - {c['id'] for c in cases})}")
    cases = [c for c in cases if c["id"] in wanted]


def progress(case, r):
    if r.get("error_kind") == "claude":
        print(f"{case['id']}: STOPPED: {r['error']}", flush=True)
    else:
        print(f"{case['id']}: {r.get('decision') or r.get('error')} ({r.get('seconds')} s)", flush=True)


if not args.score_only:
    print(f"running {len(cases)} cases with {args.model} (saved ones are skipped)", flush=True)
score = evaluation.run(args.run, cases, args.model, args.workers, progress=progress, score_only=args.score_only)
a, d = score["answers"], score["decisions"]
print(f"\n{args.run}: {score['cases_scored']} cases scored; the model failed on {len(score['failed'])} and did not reach "
      f"{len(score['not_run'])}, all counted wrong (run the same --run again to resume)")
print(f"answers correct:   {a['correct']}/{a['total']} ({a['accuracy']})")
for crit, t in score["by_criterion"].items():
    print(f"  {crit:18} {t['correct']}/{t['total']}")
print(f"decisions correct: {d['correct']}/{d['total']} ({d['accuracy']})")
print(f"answers with citation problems: {score['answers_with_citation_problems']}")
c = score["citations"]
print(f"citations: {c['given']} given, {c['pass_check']} pass the check ({c['pass_check_rate']}), "
      f"{c['in_labels']} are records the labels cite ({c['in_labels_rate']})")
for w in score["wrong"]:
    got = w["got"]
    print(f"  WRONG {w['case']} {w['criterion']}: expected {w['expected']['status']} {w['expected']['citations']}, "
          f"got {got.get('status')} {got.get('citations')} {got.get('problems') or got.get('error') or ''}")

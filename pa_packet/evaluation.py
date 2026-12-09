"""Test cases and evaluation runs, shared by the app and scripts/run_eval.py.

A test case is a packet with hand-labeled answers: those in eval/cases.json, plus any marked in the app
(output/test_cases.json). Each case carries the approval rule its labels were made under.
"""
import json
import os
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from pa_packet import agent
from pa_packet.packet import score_run

ROOT = Path(__file__).resolve().parent.parent
FILE = ROOT / "eval" / "cases.json"
APP = ROOT / "output" / "test_cases.json"


def file_cases():
    spec = json.loads(FILE.read_text(encoding="utf-8"))
    paths = {c.get("criteria", spec["criteria"]) for c in spec["cases"]}  # a case may name its own criteria file
    policy = {p: json.loads((ROOT / p).read_text(encoding="utf-8")) for p in paths}
    return [{"id": c["id"], "request": f"ServiceRequest/{c['id']}-mri", "summary": c["summary"], "source": "file",
             "policy": {"cpt": p["cpt"], "version": 1}, "approve_if": p["approve_if"], "expected": c["expected"]}
            for c in spec["cases"] for p in [policy[c.get("criteria", spec["criteria"])]]]


def app_cases():
    return json.loads(APP.read_text(encoding="utf-8"))["cases"] if APP.exists() else []


def save_app_cases(cases):
    APP.parent.mkdir(parents=True, exist_ok=True)
    tmp = APP.with_suffix(".tmp")
    tmp.write_text(json.dumps({"cases": cases}, indent=1), encoding="utf-8")
    os.replace(tmp, APP)


def all_cases():
    return file_cases() + app_cases()


def packet_of(case):
    return case["request"].split("/")[1]


def run(name, cases, model=agent.DEFAULT_MODEL, workers=2, stop=None, progress=None, score_only=False):
    """Claude answers every case not yet saved in output/runs/<name>/, so a stopped run resumes where it stopped,
    then the run is scored and the score saved. A Claude failure (usage limit, timeout) or stop ends it early; the
    case that failed and the cases not reached count as wrong until running the same name again answers them."""
    run_dir, stop = agent.RUNS / name, stop or threading.Event()

    def saved(case):
        path = run_dir / f"{packet_of(case)}.json"
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None

    def one(case):
        if stop.is_set():
            return
        r = agent.run_case(case["request"], name, model)
        if r.get("error_kind") == "claude":
            stop.set()  # usage limit, FHIR server down, ...: stop, resume later
        if progress:
            progress(case, r)

    if not score_only:
        todo = [c for c in cases if (saved(c) or {"error_kind": "claude"}).get("error_kind") == "claude"]
        with ThreadPoolExecutor(workers) as pool:
            list(pool.map(one, todo))
    results = {c["id"]: r for c in cases if (r := saved(c))}
    score = {"run": name, "model": ", ".join(sorted({r["model"] for r in results.values() if r.get("model")})),
             "cases": [c["id"] for c in cases]} | score_run(cases, results)
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "score.json").write_text(json.dumps(score, indent=1), encoding="utf-8")
    return score

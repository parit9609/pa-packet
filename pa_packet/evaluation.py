"""Test cases and evaluation runs, shared by the app and scripts/run_eval.py.

A test case is a packet with hand-labeled answers: those in eval/cases.json, plus any marked in the app (the
test_cases table). Each case carries the approval rule its labels were made under. A run's answers are in the drafts
table under its name, and its score in eval_runs.
"""
import json
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from pa_packet import agent, db
from pa_packet.packet import score_run

ROOT = Path(__file__).resolve().parent.parent
FILE = ROOT / "eval" / "cases.json"


def file_cases():
    spec = json.loads(FILE.read_text(encoding="utf-8"))
    paths = {c.get("criteria", spec["criteria"]) for c in spec["cases"]}  # a case may name its own criteria file
    policy = {p: json.loads((ROOT / p).read_text(encoding="utf-8")) for p in paths}
    return [{"id": c["id"], "request": f"ServiceRequest/{c['id']}-mri", "summary": c["summary"], "source": "file",
             "policy": {"cpt": p["cpt"], "version": 1}, "approve_if": p["approve_if"], "expected": c["expected"]}
            for c in spec["cases"] for p in [policy[c.get("criteria", spec["criteria"])]]]


def app_cases():
    """The test cases marked in the app, the most recently labeled last."""
    return [json.loads(r["data"]) for r in db.query("SELECT data FROM test_cases ORDER BY saved_at, id")]


def save_app_case(case, saved_at=None, replace=True):
    """Add a test case or change its labels; replace=False keeps one already there. True when the row was written."""
    then = ("DO UPDATE SET request = excluded.request, patient = excluded.patient, summary = excluded.summary, "
            "labeled_by = excluded.labeled_by, saved_at = excluded.saved_at, data = excluded.data"
            if replace else "DO NOTHING")
    return bool(db.query(
        "INSERT INTO test_cases (id, request, patient, summary, labeled_by, saved_at, data) VALUES (?, ?, ?, ?, ?, ?, ?) "
        f"ON CONFLICT (id) {then} RETURNING id",
        (case["id"], case["request"], case.get("patient"), case.get("summary"), case.get("labeled_by"),
         saved_at or db.stamp(), json.dumps(case))))


def remove_app_case(case_id):
    """True when there was such a test case."""
    return bool(db.query("DELETE FROM test_cases WHERE id = ? RETURNING id", (case_id,)))


def save_score(name, score, saved_at=None, replace=True):
    then = ("DO UPDATE SET model = excluded.model, saved_at = excluded.saved_at, score = excluded.score"
            if replace else "DO NOTHING")
    return bool(db.query(f"INSERT INTO eval_runs (name, model, saved_at, score) VALUES (?, ?, ?, ?) "
                         f"ON CONFLICT (name) {then} RETURNING name",
                         (name, score.get("model"), saved_at or db.now(), json.dumps(score))))


def runs():
    """Every run's score, newest first, with when it was saved."""
    return [json.loads(r["score"]) | {"saved": r["saved_at"]}
            for r in db.query("SELECT score, saved_at FROM eval_runs ORDER BY saved_at DESC, name")]


def all_cases():
    return file_cases() + app_cases()


def packet_of(case):
    return case["request"].split("/")[1]


def run(name, cases, model=agent.DEFAULT_MODEL, workers=2, stop=None, progress=None, score_only=False):
    """Claude answers every case not yet saved under the run's name, so a stopped run resumes where it stopped,
    then the run is scored and the score saved. A Claude failure (usage limit, timeout) or stop ends it early; the
    case that failed and the cases not reached count as wrong until running the same name again answers them."""
    stop = stop or threading.Event()

    def saved(case):
        return agent.saved(name, packet_of(case))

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
    save_score(name, score)
    return score

"""The drafting queue, kept in the jobs table (db.py). A packet someone asks Claude to draft waits there until the
worker takes it, so a restart loses no request and every app process sees the same queue.

    queued -> running -> done (Claude finished: a usable draft)
                      -> failed (Claude could not run or gave no usable reply, or the worker stopped too often)

A running job is leased: the worker renews lease_until every LEASE / 3 seconds while Claude works. If the worker
dies (the app restarted, the machine went down) the lease runs out and the job is queued again, at most
MAX_ATTEMPTS times. A Claude failure (usage limit, timeout) is not retried: the packet page shows it and a person
asks again. The worker drafts one packet at a time, in the order asked, which keeps plan usage predictable.

Each finished job records how long it waited and ran, its turns, tokens and API-equivalent cost: in its row, in the
audit log (agent_finished) and as one JSON line on stderr.
"""
import json
import secrets
import sys
import threading
import time
from datetime import datetime

from pa_packet import agent, db
from pa_packet.db import log, query

LEASE = 120  # seconds a worker holds a job between renewals
MAX_ATTEMPTS = 3
IDLE = 3600  # an idle worker looks at the table this often; a hosted database such as Neon can sleep in between
WAKE = threading.Event()  # set by add(), so this process's worker starts at once


def add(packet, username, model=agent.DEFAULT_MODEL, **detail):
    """Queue a draft of the packet; detail goes into the audit log. False when it is already queued or being drafted
    (jobs_one_open)."""
    job = secrets.token_hex(6)
    if not query("INSERT INTO jobs (id, packet, username, model, state, queued_at) VALUES (?, ?, ?, ?, 'queued', ?) "
                 "ON CONFLICT DO NOTHING RETURNING id", (job, packet, username, model, db.stamp())):
        return False
    log(username, "run_agent", packet, model=model, job=job, **detail)
    WAKE.set()
    return True


def waiting():
    """{packet: {"state": "drafting"} or {"state": "queued", "ahead": n}} for every job not finished."""
    rows = query("SELECT packet, state FROM jobs WHERE state IN ('queued', 'running') ORDER BY queued_at, id")
    out, ahead = {}, sum(r["state"] == "running" for r in rows)
    for r in rows:
        if r["state"] == "running":
            out[r["packet"]] = {"state": "drafting"}
        else:
            out[r["packet"]], ahead = {"state": "queued", "ahead": ahead}, ahead + 1
    return out


def claim():
    """Take the oldest queued job, or a running one whose worker stopped renewing it; None when there is none."""
    now = time.time()
    for j in query("UPDATE jobs SET state = 'failed', finished_at = ?, error = ? WHERE state = 'running' "
                   "AND lease_until < ? AND attempts >= ? RETURNING id, packet, username",
                   (db.stamp(), f"The drafting worker stopped {MAX_ATTEMPTS} times while drafting this packet. "
                                "Ask Claude again.", now, MAX_ATTEMPTS)):
        log(j["username"], "agent_finished", j["packet"], job=j["id"], error="the drafting worker kept stopping")
    # The second test of the state stops two workers taking the same job: the one that waited on the row lock
    # sees it running and updates nothing.
    rows = query("UPDATE jobs SET state = 'running', attempts = attempts + 1, started_at = ?, lease_until = ? "
                 "WHERE id = (SELECT id FROM jobs WHERE state = 'queued' OR (state = 'running' AND lease_until < ?) "
                 "ORDER BY queued_at, id LIMIT 1) AND (state = 'queued' OR lease_until < ?) RETURNING *",
                 (db.stamp(), now + LEASE, now, now))
    return rows[0] if rows else None


def run(job):
    """Draft the job's packet (agent.run_case saves the draft) and record how it went. A job this worker no longer
    holds (its lease ran out and another took it: attempts moved on) is left to that worker."""
    held = "id = ? AND attempts = ? AND state = 'running'"
    done = threading.Event()

    def renew():
        while not done.wait(LEASE / 3):
            try:
                query(f"UPDATE jobs SET lease_until = ? WHERE {held}", (time.time() + LEASE, job["id"], job["attempts"]))
            except Exception:  # noqa: BLE001 - the database is away for a moment: try again next time
                pass

    threading.Thread(target=renew, daemon=True, name=f"lease-{job['id']}").start()
    started = time.monotonic()
    try:
        r = agent.run_case(f"ServiceRequest/{job['packet']}", "app", job["model"])
    except Exception as err:  # noqa: BLE001 - recorded, so people see why there is no new draft
        r = {"error": f"{type(err).__name__}: {err}"}
    finally:
        done.set()
    usage = {"wait_seconds": round((datetime.fromisoformat(job["started_at"])
                                    - datetime.fromisoformat(job["queued_at"])).total_seconds(), 1),
             "run_seconds": round(time.monotonic() - started, 1), "turns": r.get("turns")} | (r.get("usage") or {})
    state = "failed" if r.get("error") else "done"
    if query(f"UPDATE jobs SET state = ?, finished_at = ?, lease_until = NULL, error = ?, usage = ? WHERE {held} "
             "RETURNING id", (state, db.stamp(), r.get("error"), json.dumps(usage), job["id"], job["attempts"])):
        log(job["username"], "agent_finished", job["packet"], job=job["id"], decision=r.get("decision"),
            error=r.get("error"), **usage)
    print(json.dumps({"event": "draft_finished", "job": job["id"], "packet": job["packet"], "model": job["model"],
                      "attempt": job["attempts"], "state": state} | usage), file=sys.stderr, flush=True)
    return state


def next_look():
    """Seconds until the worker must look again with nothing queued: when the first lease runs out, else IDLE."""
    t = query("SELECT MIN(lease_until) AS t FROM jobs WHERE state = 'running'")[0]["t"]
    return min(max(t - time.time(), 0) + 1, IDLE) if t is not None else IDLE


def work(stop):
    """Draft queued packets one at a time until stop is set (then set WAKE too). The app runs this in a thread."""
    while not stop.is_set():
        WAKE.clear()  # before claim(): a job added while it runs sets WAKE again, so wait() returns at once
        try:
            if job := claim():
                run(job)
                continue
            wait = next_look()
        except Exception as err:  # noqa: BLE001 - the database is away for a moment: look again soon
            print(json.dumps({"event": "queue_error", "error": f"{type(err).__name__}: {err}"}), file=sys.stderr,
                  flush=True)
            wait = 30
        WAKE.wait(wait)

"""The drafting queue (jobs.py) on the test database, with agent.run_case replaced so Claude is never called: one
open job a packet, drafted in the order asked, two workers never taking the same job, a lease that runs out,
retries and their limit, and the time, tokens and cost each job records. Needs the venv."""
import importlib.util
import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

import testdb

READY = importlib.util.find_spec("mcp")
DRAFT = {"decision": "meets_criteria", "seconds": 31, "turns": 12,
         "usage": {"input_tokens": 52000, "output_tokens": 1400, "cost_usd": 0.091}}


@unittest.skipUnless(READY, "needs the venv")
class JobTests(unittest.TestCase):
    def setUp(self):
        from pa_packet import jobs
        self.jobs, self.ran, self.results = jobs, [], []
        testdb.use(self, Path(tempfile.mkdtemp()) / "app.db")

        def run_case(request_id, run, model):
            self.ran.append((request_id, run, model))
            r = self.results.pop(0) if self.results else DRAFT
            if isinstance(r, Exception):
                raise r
            return r
        p = mock.patch.object(jobs.agent, "run_case", run_case)
        p.start()
        self.addCleanup(p.stop)

    def row(self, packet):
        return self.jobs.query("SELECT * FROM jobs WHERE packet = ? ORDER BY queued_at DESC", (packet,))[0]

    def audit(self, action):
        return [json.loads(e["detail"]) | {"by": e["username"], "packet": e["case_id"]}
                for e in self.jobs.query("SELECT * FROM audit WHERE action = ? ORDER BY id", (action,))]

    def test_one_open_job_a_packet_drafted_in_the_order_asked(self):
        jobs = self.jobs
        self.assertTrue(jobs.add("p1", "sam", pa_needed="yes"))
        self.assertTrue(jobs.add("p2", "rita"))
        self.assertFalse(jobs.add("p1", "alice"))  # already waiting
        self.assertEqual(jobs.waiting(), {"p1": {"state": "queued", "ahead": 0}, "p2": {"state": "queued", "ahead": 1}})
        job = jobs.claim()
        self.assertEqual((job["packet"], job["attempts"], job["state"]), ("p1", 1, "running"))
        self.assertEqual(jobs.waiting(), {"p1": {"state": "drafting"}, "p2": {"state": "queued", "ahead": 1}})
        self.assertFalse(jobs.add("p1", "alice"))  # being drafted
        self.assertEqual(jobs.run(job), "done")
        self.assertEqual(self.ran, [("ServiceRequest/p1", "app", "sonnet")])
        self.assertEqual(jobs.waiting(), {"p2": {"state": "queued", "ahead": 0}})
        self.assertTrue(jobs.add("p1", "alice"))  # finished, so it may be asked for again

        self.assertEqual(self.row("p1")["state"], "queued")  # the new one
        done = self.jobs.query("SELECT * FROM jobs WHERE state = 'done'")[0]
        usage = json.loads(done["usage"])
        self.assertEqual((usage["turns"], usage["input_tokens"], usage["output_tokens"], usage["cost_usd"]),
                         (12, 52000, 1400, 0.091))
        self.assertGreaterEqual(usage["wait_seconds"], 0)
        self.assertIsNone(done["lease_until"])
        asked, finished = self.audit("run_agent"), self.audit("agent_finished")
        self.assertEqual((asked[0]["by"], asked[0]["packet"], asked[0]["pa_needed"], asked[0]["job"]),
                         ("sam", "p1", "yes", done["id"]))
        self.assertEqual((finished[0]["by"], finished[0]["decision"], finished[0]["cost_usd"]), ("sam", "meets_criteria", 0.091))

    def test_a_claude_failure_is_recorded_and_not_retried(self):
        self.results = [{"error": "Claude usage limit reached", "error_kind": "claude"}, RuntimeError("boom")]
        for packet in ("p1", "p2"):
            self.jobs.add(packet, "sam")
            self.assertEqual(self.jobs.run(self.jobs.claim()), "failed")
        self.assertEqual((self.row("p1")["error"], self.row("p2")["error"]), ("Claude usage limit reached", "RuntimeError: boom"))
        self.assertIsNone(self.jobs.claim())
        self.assertEqual([f["error"] for f in self.audit("agent_finished")], ["Claude usage limit reached", "RuntimeError: boom"])

    def test_a_job_whose_worker_stopped_goes_back_then_fails(self):
        jobs, later = self.jobs, lambda n: mock.patch.object(self.jobs.time, "time", return_value=time.time() + n)
        jobs.add("p1", "sam")
        first = jobs.claim()
        self.assertIsNone(jobs.claim())  # held
        self.assertAlmostEqual(jobs.next_look(), jobs.LEASE + 1, delta=1)  # look again when the lease runs out
        with later(jobs.LEASE + 1):
            second = jobs.claim()  # the first worker stopped renewing: taken again
        self.assertEqual((second["id"], second["attempts"]), (first["id"], 2))
        jobs.run(first)  # the first worker comes back late: its result is not recorded over the second's job
        self.assertEqual((self.row("p1")["state"], self.row("p1")["attempts"]), ("running", 2))
        with later(2 * jobs.LEASE + 2):
            self.assertEqual(jobs.claim()["attempts"], 3)
        with later(3 * jobs.LEASE + 3):
            self.assertIsNone(jobs.claim())  # three tries are enough
        self.assertEqual(self.row("p1")["state"], "failed")
        self.assertIn("stopped 3 times", self.row("p1")["error"])
        self.assertEqual(self.audit("agent_finished")[-1]["error"], "the drafting worker kept stopping")
        self.assertEqual(jobs.next_look(), jobs.IDLE)

    def test_two_workers_never_take_the_same_job(self):
        for i in range(5):
            self.jobs.add(f"p{i}", "sam")
            start, got = threading.Barrier(2), []

            def take(start=start, got=got):
                start.wait()
                got.append(self.jobs.claim())
            threads = [threading.Thread(target=take) for _ in range(2)]
            for t in threads:
                t.start()
            for t in threads:
                t.join(10)
            self.assertEqual(sorted(j["packet"] if j else "" for j in got), ["", f"p{i}"])
            self.jobs.query("UPDATE jobs SET state = 'done' WHERE packet = ?", (f"p{i}",))

    def test_the_worker_drafts_until_stopped(self):
        stop = threading.Event()
        worker = threading.Thread(target=self.jobs.work, args=(stop,), daemon=True)
        worker.start()
        self.jobs.add("p1", "sam")  # wakes the worker at once: no polling
        for _ in range(100):
            if self.row("p1")["state"] == "done":
                break
            time.sleep(0.05)
        self.assertEqual(self.row("p1")["state"], "done")
        stop.set()
        self.jobs.WAKE.set()
        worker.join(5)
        self.assertFalse(worker.is_alive())


if __name__ == "__main__":
    unittest.main()

"""The agent and the evaluation with `claude -p` replaced by a fake, so Claude is never called: the command it would
run (plan only, no API key, no file tools), how its failures are reported, the re-check of every answer, and how a
failed or timed-out run lowers the evaluation score. Needs the venv."""
import importlib.util
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

READY = importlib.util.find_spec("mcp")
ROOT = Path(__file__).resolve().parent.parent
POLICY = json.loads((ROOT / "criteria/lumbar_mri_sample.json").read_text(encoding="utf-8")) | {"version": 1}
GOOD = {"pain_duration": {"status": "met", "citations": ["Condition/lbp"], "reason": "8 weeks"},
        "conservative_care": {"status": "met", "citations": ["Procedure/pt"], "reason": "6 weeks of therapy"},
        "recent_evaluation": {"status": "met", "citations": ["Encounter/e1"], "reason": "seen 10 days ago"},
        "red_flag": {"status": "not_met", "citations": ["DocumentReference/n1"], "reason": "no red flags"}}


def done(reply, code=0, stderr=""):
    """What `claude -p --output-format json` prints when it finishes."""
    return subprocess.CompletedProcess([], code, stdout=json.dumps(reply), stderr=stderr)


def claude_says(text):
    return done({"type": "result", "is_error": False, "result": text, "num_turns": 7})


def check_answer(request_id, criterion, status, citations):
    """Stands in for the MCP tool: a record ID with "made-up" in it does not exist."""
    return {"problems": [f"cited record does not exist: {c}" for c in citations if "made-up" in c]}


class FakeClaude(unittest.TestCase):
    def setUp(self):
        from pa_packet import agent
        self.agent, self.calls, self.real_claude_exe = agent, [], agent.claude_exe
        for p in (mock.patch.object(agent, "claude_exe", lambda: "claude"),
                  mock.patch.object(agent, "RUNS", Path(tempfile.mkdtemp()) / "runs"),
                  mock.patch.object(agent.mcp_server, "get_policy", lambda request_id: POLICY),
                  mock.patch.object(agent.mcp_server, "check_answer", check_answer)):
            p.start()
            self.addCleanup(p.stop)

    def fake_claude(self, *results):
        """subprocess.run that records each call and returns (or raises) the next result."""
        results = list(results)

        def run(cmd, **kw):
            self.calls.append((cmd, kw))
            r = results.pop(0)
            if isinstance(r, Exception):
                raise r
            return r
        return mock.patch.object(self.agent.subprocess, "run", run)


@unittest.skipUnless(READY, "needs the venv")
class AgentTests(FakeClaude):
    def test_claude_runs_on_the_plan_with_only_the_pa_packet_tools(self):
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "sk-ant-not-a-real-key"}), \
                self.fake_claude(claude_says(json.dumps(GOOD))):
            self.agent.fill_packet("ServiceRequest/c01-mri")
        cmd, kw = self.calls[0]
        self.assertNotIn("ANTHROPIC_API_KEY", kw["env"])  # never an API account
        self.assertEqual(cmd[:2], ["claude", "-p"])
        self.assertIn("ServiceRequest/c01-mri", cmd[2])
        self.assertEqual(cmd[cmd.index("--tools") + 1], "")  # no file tools: the answer key in eval/ stays unread
        self.assertEqual(cmd[cmd.index("--allowedTools") + 1], "mcp__pa-packet")
        self.assertEqual(cmd[cmd.index("--mcp-config") + 1], str(ROOT / ".mcp.json"))
        self.assertIn("--strict-mcp-config", cmd)
        self.assertEqual((cmd[cmd.index("--model") + 1], cmd[cmd.index("--output-format") + 1]), ("sonnet", "json"))
        self.assertEqual((kw["cwd"], kw["timeout"]), (self.agent.ROOT, 15 * 60))

    def test_claude_failures_become_agent_errors(self):
        for result, message in [
            (subprocess.TimeoutExpired("claude", 900), "did not finish within 15 minutes"),
            (subprocess.CompletedProcess([], 1, stdout="", stderr="Not logged in · Please run /login"), "Not logged in"),
            (done({"is_error": True, "result": "Claude usage limit reached"}, code=1), "usage limit reached"),
            (done({"is_error": False, "result": "unknown option --foo"}, code=2), "unknown option"),
        ]:
            with self.subTest(message), self.fake_claude(result), self.assertRaisesRegex(self.agent.AgentError, message):
                self.agent.run_claude(["hi"], "sonnet")

    def test_finding_claude(self):
        find, tmp = self.real_claude_exe, Path(tempfile.mkdtemp())
        exe = tmp / "node_modules" / "@anthropic-ai" / "claude-code" / "bin" / "claude.exe"
        with mock.patch.dict(os.environ, {"CLAUDE_BIN": "/opt/claude"}):
            self.assertEqual(find(), "/opt/claude")
        with mock.patch.dict(os.environ, {"CLAUDE_BIN": str(tmp / "claude.cmd")}):
            with self.assertRaisesRegex(self.agent.AgentError, "is a batch file"):
                find()
            exe.parent.mkdir(parents=True)
            exe.touch()
            self.assertEqual(find(), str(exe))  # the npm shim's real exe, so cmd.exe never parses the prompt
        with mock.patch.dict(os.environ, {"CLAUDE_BIN": ""}), mock.patch.object(self.agent.shutil, "which", lambda n: None):
            with self.assertRaisesRegex(self.agent.AgentError, "not installed"):
                find()

    def test_every_answer_is_checked_again(self):
        reply = GOOD | {"conservative_care": {"status": "met", "citations": ["Procedure/made-up"], "reason": "x"}}
        del reply["red_flag"]
        with self.fake_claude(claude_says("Here it is:\n```json\n" + json.dumps(reply) + "\n```")):
            r = self.agent.fill_packet("ServiceRequest/c01-mri")
        self.assertEqual(r["answers"]["pain_duration"]["problems"], [])
        self.assertEqual(r["answers"]["conservative_care"]["problems"], ["cited record does not exist: Procedure/made-up"])
        self.assertEqual(r["answers"]["red_flag"], {"status": None, "citations": [], "reason": "", "problems": ["no answer"]})
        self.assertEqual(r["decision"], "needs_more_information")  # both count as insufficient, never as met
        self.assertEqual((r["model"], r["policy"], r["turns"]), ("sonnet", {"cpt": "72148", "version": 1}, 7))

    def test_a_clean_reply_meets_the_policy(self):
        with self.fake_claude(claude_says(json.dumps(GOOD))):
            self.assertEqual(self.agent.fill_packet("ServiceRequest/c01-mri")["decision"], "meets_criteria")

    def test_a_reply_that_is_not_json_is_kept_as_an_error(self):
        with self.fake_claude(claude_says("I could not find the records.")):
            r = self.agent.fill_packet("ServiceRequest/c01-mri")
        self.assertEqual((r["error_kind"], r["reply"]), ("reply", "I could not find the records."))
        self.assertNotIn("decision", r)

    def test_a_policy_approved_while_claude_drafts_stops_the_draft(self):
        versions = iter([POLICY, POLICY | {"version": 2}])
        with mock.patch.object(self.agent.mcp_server, "get_policy", lambda request_id: next(versions)), \
                self.fake_claude(claude_says(json.dumps(GOOD))), \
                self.assertRaisesRegex(self.agent.AgentError, "new version of the policy"):
            self.agent.fill_packet("ServiceRequest/c01-mri")

    def test_a_failed_run_is_saved_as_a_claude_error(self):
        with self.fake_claude(subprocess.TimeoutExpired("claude", 900)):
            r = self.agent.run_case("ServiceRequest/c01-mri", "t")
        saved = json.loads((self.agent.RUNS / "t" / "c01-mri.json").read_text(encoding="utf-8"))
        self.assertEqual((r["error_kind"], saved["error_kind"]), ("claude", "claude"))
        self.assertIn("did not finish", saved["error"])

    def test_policy_drafts_see_only_the_pasted_text(self):
        with self.fake_claude(claude_says('{"cpt": "73721", "criteria": []}')):
            self.assertEqual(self.agent.draft_policy("Knee MRI is covered when ...")["cpt"], "73721")
        cmd, kw = self.calls[0]
        self.assertEqual((kw["input"], cmd[cmd.index("--tools") + 1]), ("Knee MRI is covered when ...", ""))
        self.assertNotIn("--mcp-config", cmd)
        self.assertIn("--strict-mcp-config", cmd)  # and so no MCP server at all
        with self.fake_claude(claude_says("Sorry, no."), claude_says("[1, 2]")):
            for _ in range(2):
                with self.assertRaisesRegex(self.agent.AgentError, "not a JSON object"):
                    self.agent.draft_policy("text")


@unittest.skipUnless(READY, "needs the venv")
class EvaluationTests(FakeClaude):
    """evaluation.run end to end, with the fake Claude above."""

    def setUp(self):
        super().setUp()
        from pa_packet import evaluation
        self.evaluation = evaluation
        expected = {c: {"status": a["status"], "citations": a["citations"]} for c, a in GOOD.items()}
        self.cases = [{"id": i, "request": f"ServiceRequest/{i}-mri", "approve_if": POLICY["approve_if"],
                       "expected": expected} for i in ("c01", "c02", "c03")]

    def run_eval(self, *results):
        with self.fake_claude(*results):
            return self.evaluation.run("t", self.cases, workers=1)

    def test_a_failed_run_lowers_the_score_and_resumes(self):
        right = claude_says(json.dumps(GOOD))
        score = self.run_eval(right, subprocess.TimeoutExpired("claude", 900))  # c02 times out; c03 is never reached
        self.assertEqual((score["failed"], score["not_run"]), (["c02"], ["c03"]))
        self.assertEqual((score["answers"]["correct"], score["answers"]["total"]), (4, 12))
        self.assertEqual((score["decisions"]["correct"], score["decisions"]["total"]), (1, 3))
        saved = json.loads((self.agent.RUNS / "t" / "score.json").read_text(encoding="utf-8"))
        self.assertEqual(saved["answers"]["accuracy"], 0.333)

        self.calls.clear()
        score = self.run_eval(right, right)  # the same run again: only c02 and c03 are asked
        self.assertEqual(len(self.calls), 2)
        self.assertEqual((score["failed"], score["not_run"], score["answers"]["accuracy"]), ([], [], 1.0))

    def test_a_wrong_or_unreadable_answer_is_counted_wrong(self):
        wrong = GOOD | {"red_flag": {"status": "met", "citations": ["DocumentReference/n1"], "reason": "x"}}
        score = self.run_eval(claude_says(json.dumps(wrong)), claude_says("no JSON here"), claude_says(json.dumps(GOOD)))
        self.assertEqual((score["answers"]["correct"], score["answers"]["total"]), (7, 12))
        self.assertEqual(score["by_criterion"]["red_flag"], {"correct": 1, "total": 3, "accuracy": 0.333})
        self.assertEqual((score["failed"], score["not_run"]), ([], []))


if __name__ == "__main__":
    unittest.main()

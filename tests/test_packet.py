import itertools
import json
import unittest
from pathlib import Path

from pa_packet.packet import RuleError, answer_correct, decide, parse_reply, parse_rule, rule_ids, score_run

ROOT = Path(__file__).resolve().parent.parent
LUMBAR = json.loads((ROOT / "criteria/lumbar_mri_sample.json").read_text(encoding="utf-8"))["approve_if"]
MET = {"pain_duration": "met", "conservative_care": "met", "recent_evaluation": "met", "red_flag": "not_met"}


def old_decide(s):
    """The lumbar rule as it was hard-coded before rules were read from each policy."""
    def rule(ok):
        return ok("recent_evaluation") and (ok("red_flag") or (ok("pain_duration") and ok("conservative_care")))
    if rule(lambda c: s.get(c) == "met"):
        return "meets_criteria"
    if rule(lambda c: s.get(c) in ("met", "insufficient", None)):
        return "needs_more_information"
    return "does_not_meet"


class PacketTests(unittest.TestCase):
    def test_decide(self):
        self.assertEqual(decide(MET, LUMBAR), "meets_criteria")
        self.assertEqual(decide(MET | {"conservative_care": "not_met", "red_flag": "met"}, LUMBAR), "meets_criteria")
        self.assertEqual(decide(MET | {"conservative_care": "insufficient"}, LUMBAR), "needs_more_information")
        self.assertEqual(decide(MET | {"conservative_care": "not_met"}, LUMBAR), "does_not_meet")
        self.assertEqual(decide(MET | {"recent_evaluation": "not_met", "red_flag": "met"}, LUMBAR), "does_not_meet")
        self.assertEqual(decide({}, LUMBAR), "needs_more_information")

    def test_read_rule_gives_the_old_answer_for_every_combination(self):
        ids = list(MET)
        for combo in itertools.product(["met", "not_met", "insufficient", None], repeat=4):
            s = {c: v for c, v in zip(ids, combo, strict=True) if v}
            self.assertEqual(decide(s, LUMBAR), old_decide(s), s)

    def test_rule_parser(self):
        self.assertEqual(parse_rule("a is met"), ("met", "a"))
        self.assertEqual(parse_rule("a is met and (b is met OR c is met)"),
                         ("and", [("met", "a"), ("or", [("met", "b"), ("met", "c")])]))
        self.assertEqual(rule_ids(parse_rule(LUMBAR)), set(MET))
        for bad in ("", "a", "a is", "a is not_met", "NOT a is met", "a is met b is met", "(a is met",
                    "a is met AND", "A is met", "and is met", "a is met OR )"):
            with self.subTest(bad), self.assertRaises(RuleError):
                parse_rule(bad)
        knee = "xray is met AND (exam_findings is met OR conservative_care is met)"
        self.assertEqual(decide({"xray": "met", "conservative_care": "met"}, knee), "meets_criteria")
        self.assertEqual(decide({"xray": "met", "exam_findings": "not_met", "conservative_care": "not_met"}, knee),
                         "does_not_meet")
        self.assertEqual(decide({"xray": "insufficient", "exam_findings": "met"}, knee), "needs_more_information")

    def test_parse_reply_in_fence(self):
        self.assertEqual(parse_reply('Here:\n```json\n{"a": {"status": "met"}}\n```'), {"a": {"status": "met"}})
        with self.assertRaises(ValueError):
            parse_reply("I could not find the records.")

    def test_answer_correct(self):
        exp = {"status": "met", "citations": ["Condition/a", "Encounter/b"]}
        self.assertTrue(answer_correct(exp, {"status": "met", "citations": ["Encounter/b"], "problems": []}))
        self.assertFalse(answer_correct(exp, {"status": "met", "citations": ["Encounter/x"], "problems": []}))
        self.assertFalse(answer_correct(exp, {"status": "met", "citations": ["Encounter/b", "Condition/made-up"],
                                              "problems": ["cited record does not exist: Condition/made-up"]}))
        self.assertTrue(answer_correct({"status": "insufficient", "citations": []},
                                       {"status": "insufficient", "citations": [], "problems": []}))

    def test_failed_and_unfinished_claude_runs_count_as_wrong(self):
        case = {"id": "c01", "approve_if": LUMBAR, "expected": {k: {"status": v, "citations": []} for k, v in MET.items()}}
        good = {"answers": {k: {"status": v, "citations": [], "problems": []} for k, v in MET.items()},
                "decision": "meets_criteria"}
        timed_out = {"error": "Claude did not finish within 15 minutes", "error_kind": "claude"}
        cases = [case, case | {"id": "c02"}, case | {"id": "c03"}]
        s = score_run(cases, {"c01": good, "c02": timed_out})  # c03: the run stopped before it
        self.assertEqual((s["answers"]["correct"], s["answers"]["total"], s["answers"]["accuracy"]), (4, 12, 0.333))
        self.assertEqual((s["decisions"]["correct"], s["decisions"]["total"]), (1, 3))
        self.assertEqual((s["cases_scored"], s["failed"], s["not_run"]), (3, ["c02"], ["c03"]))
        self.assertEqual({w["case"] for w in s["wrong"]}, {"c02", "c03"})
        self.assertIn("did not finish", next(w for w in s["wrong"] if w["case"] == "c02")["got"]["error"])
        self.assertEqual(score_run(cases[:1], {"c01": good})["answers"]["accuracy"], 1.0)  # the same case alone

    def test_citation_counts(self):
        case = {"id": "c01", "approve_if": LUMBAR, "expected": {
            "pain_duration": {"status": "met", "citations": ["Condition/a"]},
            "red_flag": {"status": "not_met", "citations": ["DocumentReference/n"]}}}
        got = {"answers": {
            "pain_duration": {"status": "met", "citations": ["Condition/a", "Encounter/v", "Condition/made-up"],
                              "problems": ["cited record does not exist: Condition/made-up"]},
            "red_flag": {"status": "not_met", "citations": ["DocumentReference/n"], "problems": []}}}
        self.assertEqual(score_run([case], {"c01": got})["citations"],
                         {"given": 4, "pass_check": 3, "in_labels": 2, "pass_check_rate": 0.75, "in_labels_rate": 0.5})

    def test_time_tokens_and_cost_are_added_up(self):
        case = {"id": "c01", "approve_if": LUMBAR, "expected": {"red_flag": {"status": "not_met", "citations": []}}}
        ran = lambda s, cost: {"seconds": s, "usage": {"input_tokens": 100, "output_tokens": 10, "cost_usd": cost}}  # noqa: E731
        cases = [case, case | {"id": "c02"}, case | {"id": "c03"}, case | {"id": "c04"}]
        s = score_run(cases, {"c01": ran(20, 0.05), "c02": ran(30, 0.03), "c03": {"error": "x", "error_kind": "claude"}})
        self.assertEqual(s["usage"], {"seconds": 50, "input_tokens": 200, "output_tokens": 20, "cost_usd": 0.08})
        self.assertIsNone(score_run(cases[:1], {"c01": {"seconds": 5}})["usage"]["cost_usd"])  # unknown, not free


if __name__ == "__main__":
    unittest.main()

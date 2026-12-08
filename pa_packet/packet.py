"""Pure functions on a filled packet: read Claude's reply, apply the approval rule, score it against the
hand labels. Standard library only."""
import json

APPROVE_IF = ("recent_evaluation is met AND (red_flag is met OR (pain_duration is met AND "
              "conservative_care is met))")  # must equal approve_if in the policy; a test checks


def parse_reply(text):
    """The JSON object in Claude's reply, which may be wrapped in a ```json fence."""
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < start:
        raise ValueError("no JSON object in the reply")
    return json.loads(text[start:end + 1])


def decide(statuses):
    """APPROVE_IF applied to {criterion: status}. A missing status counts as insufficient. When the rule fails,
    the outcome is needs_more_information if insufficient answers could still make it pass, else does_not_meet."""
    def rule(ok):
        return ok("recent_evaluation") and (ok("red_flag") or (ok("pain_duration") and ok("conservative_care")))
    if rule(lambda c: statuses.get(c) == "met"):
        return "meets_criteria"
    if rule(lambda c: statuses.get(c) in ("met", "insufficient", None)):
        return "needs_more_information"
    return "does_not_meet"


def answer_correct(expected, got):
    """Right status, at least one of the labeled records cited, and no citation problems."""
    if not got or got.get("problems") or got.get("status") != expected["status"]:
        return False
    return not expected["citations"] or bool(set(expected["citations"]) & set(got.get("citations") or []))


def score_run(cases, results):
    """cases: eval/cases.json entries. results: {case_id: agent result}. A case whose Claude run failed (usage
    limit, timeout) is not scored; a reply that could not be read counts as wrong on every criterion."""
    by_criterion, wrong, not_scored = {}, [], []
    decisions_ok = scored = problem_answers = 0
    for case in cases:
        result = results.get(case["id"])
        if result is None or result.get("error_kind") == "claude":
            not_scored.append(case["id"])
            continue
        scored += 1
        answers = result.get("answers") or {}
        for crit, expected in case["expected"].items():
            got = answers.get(crit)
            ok = answer_correct(expected, got)
            tally = by_criterion.setdefault(crit, {"correct": 0, "total": 0})
            tally["correct"] += ok
            tally["total"] += 1
            problem_answers += bool(got and got.get("problems"))
            if not ok:
                wrong.append({"case": case["id"], "criterion": crit, "expected": expected,
                              "got": got or {"error": result.get("error")}})
        expected_decision = decide({c: e["status"] for c, e in case["expected"].items()})
        decisions_ok += result.get("decision") == expected_decision
    correct = sum(t["correct"] for t in by_criterion.values())
    total = sum(t["total"] for t in by_criterion.values())
    return {
        "cases_scored": scored, "not_scored": not_scored,
        "answers": {"correct": correct, "total": total, "accuracy": round(correct / total, 3) if total else None},
        "by_criterion": {c: t | {"accuracy": round(t["correct"] / t["total"], 3)} for c, t in by_criterion.items()},
        "decisions": {"correct": decisions_ok, "total": scored,
                      "accuracy": round(decisions_ok / scored, 3) if scored else None},
        "answers_with_citation_problems": problem_answers,
        "wrong": wrong,
    }

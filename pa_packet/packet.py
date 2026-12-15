"""Pure functions on a filled packet: read Claude's reply, apply a policy's approval rule, score answers against
hand labels. Standard library only."""
import json
import re


class RuleError(ValueError):
    """The approval rule cannot be read; the message says where."""


def parse_reply(text):
    """The JSON object in Claude's reply, which may be wrapped in a ```json fence."""
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < start:
        raise ValueError("no JSON object in the reply")
    return json.loads(text[start:end + 1])


def parse_rule(rule):
    """A policy's approve_if as a tree: ("met", id), ("and", [...]) or ("or", [...]). Only "<criterion> is met",
    AND, OR and brackets are allowed: with no NOT, an insufficient answer can only help the rule pass, which
    decide relies on."""
    tokens, pos = re.findall(r"[()]|[^\s()]+", rule or ""), 0

    def peek():
        return tokens[pos].upper() if pos < len(tokens) else ""

    def take(word=None):
        nonlocal pos
        if pos >= len(tokens) or (word and tokens[pos].lower() != word.lower()):
            where = "at the end" if pos >= len(tokens) else f"before {tokens[pos]!r}"
            raise RuleError(f"expected {word or 'a short name'} {where}")
        pos += 1
        return tokens[pos - 1]

    def either():
        parts = [both()]
        while peek() == "OR":
            take()
            parts.append(both())
        return parts[0] if len(parts) == 1 else ("or", parts)

    def both():
        parts = [one()]
        while peek() == "AND":
            take()
            parts.append(one())
        return parts[0] if len(parts) == 1 else ("and", parts)

    def one():
        if peek() == "(":
            take()
            node = either()
            take(")")
            return node
        cid = take()
        if not re.fullmatch(r"[a-z][a-z0-9_]*", cid) or cid.upper() in ("AND", "OR", "NOT"):
            raise RuleError(f"{cid!r} is not a short name")
        take("is")
        take("met")
        return ("met", cid)

    tree = either()
    if pos < len(tokens):
        raise RuleError(f"unexpected {tokens[pos]!r}: join conditions with AND or OR")
    return tree


def rule_ids(tree):
    return {tree[1]} if tree[0] == "met" else set().union(*map(rule_ids, tree[1]))


def holds(tree, ok):
    if tree[0] == "met":
        return ok(tree[1])
    return (all if tree[0] == "and" else any)(holds(t, ok) for t in tree[1])


def decide(statuses, rule):
    """The approval rule applied to {criterion: status}. A missing status counts as insufficient. When the rule
    fails, the outcome is needs_more_information if insufficient answers could still make it pass, else
    does_not_meet."""
    tree = parse_rule(rule)
    if holds(tree, lambda c: statuses.get(c) == "met"):
        return "meets_criteria"
    if holds(tree, lambda c: statuses.get(c) in ("met", "insufficient", None)):
        return "needs_more_information"
    return "does_not_meet"


def answer_correct(expected, got):
    """Right status, at least one of the labeled records cited, and no citation problems."""
    if not got or got.get("problems") or got.get("status") != expected["status"]:
        return False
    return not expected["citations"] or bool(set(expected["citations"]) & set(got.get("citations") or []))


def score_run(cases, results):
    """cases: test cases with id, request, expected and approve_if. results: {case_id: agent result}. Every case
    counts. One whose Claude run failed (usage limit, timeout), that the run never reached, or whose reply could not
    be read is wrong on every criterion and in its decision, so a failure lowers the score instead of leaving it out."""
    by_criterion, wrong, failed, not_run = {}, [], [], []
    decisions_ok = problem_answers = 0
    cites = {"given": 0, "pass_check": 0, "in_labels": 0}
    usage = {"seconds": 0, "input_tokens": 0, "output_tokens": 0, "cost_usd": None}
    for case in cases:
        result = results.get(case["id"])
        for k in ("input_tokens", "output_tokens", "cost_usd"):
            if (n := ((result or {}).get("usage") or {}).get(k)) is not None:
                usage[k] = (usage[k] or 0) + n
        usage["seconds"] += (result or {}).get("seconds") or 0
        if result is None:
            not_run.append(case["id"])
            result = {"error": "not run: the run stopped before this case; run it again to resume"}
        elif result.get("error_kind") == "claude":
            failed.append(case["id"])
        answers = result.get("answers") or {}
        for crit, expected in case["expected"].items():
            got = answers.get(crit)
            ok = answer_correct(expected, got)
            tally = by_criterion.setdefault(crit, {"correct": 0, "total": 0})
            tally["correct"] += ok
            tally["total"] += 1
            problem_answers += bool(got and got.get("problems"))
            for c in (got or {}).get("citations") or []:
                cites["given"] += 1
                cites["pass_check"] += not any(p.startswith("cited record") and p.endswith(f": {c}")
                                               for p in got.get("problems") or [])
                cites["in_labels"] += c in expected["citations"]
            if not ok:
                wrong.append({"case": case["id"], "request": case.get("request"), "criterion": crit, "expected": expected,
                              "got": got or {"error": result.get("error")}})
        expected_decision = decide({c: e["status"] for c, e in case["expected"].items()}, case["approve_if"])
        decisions_ok += result.get("decision") == expected_decision
    correct = sum(t["correct"] for t in by_criterion.values())
    total = sum(t["total"] for t in by_criterion.values())
    return {
        "cases_scored": len(cases), "failed": failed, "not_run": not_run,
        "answers": {"correct": correct, "total": total, "accuracy": round(correct / total, 3) if total else None},
        "by_criterion": {c: t | {"accuracy": round(t["correct"] / t["total"], 3)} for c, t in by_criterion.items()},
        "decisions": {"correct": decisions_ok, "total": len(cases),
                      "accuracy": round(decisions_ok / len(cases), 3) if cases else None},
        "answers_with_citation_problems": problem_answers,
        # pass_check: the record exists, is this patient's and is not entered in error. in_labels: one of the
        # records the hand label cites; the labels list the main evidence, not every record that supports it.
        "citations": cites | {f"{k}_rate": round(cites[k] / cites["given"], 3) if cites["given"] else None
                              for k in ("pass_check", "in_labels")},
        # the runs' own time added up (two run at once, so the wall clock is shorter), tokens, API-equivalent cost
        "usage": usage | {"cost_usd": round(usage["cost_usd"], 4) if usage["cost_usd"] is not None else None},
        "wrong": wrong,
    }

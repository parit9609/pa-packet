"""Checks every answer must pass before a human sees the packet."""

STATUSES = {"met", "not_met", "insufficient"}


def check_answer(answer: dict, record_ids: set[str]) -> list[str]:
    """Return a list of problems. An empty list means the answer is allowed.

    This checks that cited records exist. It does not check that they
    support the answer; the eval suite has to measure that.
    """
    problems = []
    status = answer.get("status")
    citations = answer.get("citations", [])

    if status not in STATUSES:
        problems.append(f"unknown status: {status}")
    if status in {"met", "not_met"} and not citations:
        problems.append("answer has no citation")
    problems += [f"cited record does not exist: {c}" for c in citations if c not in record_ids]
    return problems

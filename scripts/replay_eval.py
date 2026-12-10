"""Deterministic evaluation without Claude. Every hand label in eval/cases.json is sent through the same pipeline as
Claude's answers, as if Claude had given it: the MCP tools' citation check against the FHIR server, the policy's
approval rule and the scoring. GitHub runs it on every push (.github/workflows/tests.yml).

    .venv/Scripts/python scripts/replay_eval.py     # needs the FHIR server with the 69 cases loaded (README)

It must score 100%. Anything less means the pipeline and the labels disagree: a cited record is missing or belongs
to another patient, or a decision rule changed. It says nothing about how well Claude does, and its 100% is not an
accuracy claim: the labels were written with Claude and no clinician has reviewed them yet.
"""
import json
import sys
import tempfile
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from pa_packet import agent, db, evaluation  # noqa: E402

cases = evaluation.file_cases()
labels = {c["request"]: c["expected"] for c in cases}


def replay(request_id, model, first_criterion):
    """What `claude -p` would print, with the hand labels as the answers."""
    answers = {crit: label | {"reason": "hand label"} for crit, label in labels[request_id].items()}
    return {"result": json.dumps(answers), "num_turns": 0}


with tempfile.TemporaryDirectory() as tmp, \
        mock.patch.object(agent, "ask_claude", replay), \
        mock.patch.object(db, "DATABASE_URL", None), \
        mock.patch.object(db, "DB", Path(tmp) / "replay.db"):  # a database of its own: the shipped policies, no drafts
    score = evaluation.run("replay", cases, model="replay", workers=4)

a, d = score["answers"], score["decisions"]
print(f"replayed {len(cases)} cases: answers {a['correct']}/{a['total']}, decisions {d['correct']}/{d['total']}, "
      f"answers with citation problems {score['answers_with_citation_problems']}")
for w in score["wrong"]:
    print(f"  DISAGREES {w['case']} {w['criterion']}: label {w['expected']}, pipeline gave {w['got']}")
sys.exit(0 if a["correct"] == a["total"] and d["correct"] == d["total"] and not score["failed"] else 1)

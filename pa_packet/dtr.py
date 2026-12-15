"""DTR-shaped export (Da Vinci Documentation Templates and Rules): a coverage policy as a FHIR R4 Questionnaire, and
a packet (Claude's draft with the human review) as the QuestionnaireResponse that answers it.

Each criterion is a group: the policy's own words for met, not met and insufficient (display text), the answer, the
records cited for it, and why. A last question carries the outcome under the approval rule. Not a full DTR app: no
CQL pre-fill rules, no SMART launch and no $questionnaire-package. The pre-fill here is Claude's draft, which a
person reviews. Standard library only.
"""
from pa_packet.packet import decide
from pa_packet.records import CPT, SYNTHETIC

ANSWER, OUTCOME = "urn:pa-packet:answer", "urn:pa-packet:outcome"
# example.org: no real server serves these; a FHIR validator resolves an http canonical, not a urn
BASE = "http://example.org/pa-packet/Questionnaire"
LABEL = {"met": "Met", "not_met": "Not met", "insufficient": "Insufficient", "meets_criteria": "Meets criteria",
         "needs_more_information": "Needs more information", "does_not_meet": "Does not meet criteria"}
STATUSES = ("met", "not_met", "insufficient")
OUTCOMES = ("meets_criteria", "needs_more_information", "does_not_meet")


def canonical(cpt, version=None):
    return f"{BASE}/{cpt}" + (f"|{version}" if version else "")


def coding(system, code):
    return {"system": system, "code": code, "display": LABEL[code]}


def guide(c):
    """The policy's words for one criterion, as one paragraph."""
    lists = [x for k in ("red_flags", "findings") for x in c.get(k, [])]
    return " ".join([f"What counts: {c['counts']}" if c.get("counts") else "",
                     f"Any of: {'; '.join(lists)}." if lists else "",
                     *(f"{LABEL[s]} when: {c[s]}" for s in STATUSES)]).strip()


def outcome_text(policy):
    return f"Outcome under the approval rule: {policy['approve_if']}"


def questionnaire(v):
    """v: a policy version as policies.get returns it."""
    p = v["policy"]
    items = [{"linkId": c["id"], "text": c["question"], "type": "group", "required": True, "item": [
        {"linkId": f"{c['id']}.guide", "text": guide(c), "type": "display"},
        {"linkId": f"{c['id']}.answer", "text": "Answer", "type": "choice", "required": True,
         "answerOption": [{"valueCoding": coding(ANSWER, s)} for s in STATUSES]},
        {"linkId": f"{c['id']}.evidence", "text": "Records that support the answer", "type": "reference",
         "repeats": True},
        {"linkId": f"{c['id']}.reason", "text": "Why", "type": "text"}]} for c in p["criteria"]]
    items.append({"linkId": "outcome", "text": outcome_text(p), "type": "choice",
                  "readOnly": True, "answerOption": [{"valueCoding": coding(OUTCOME, o)} for o in OUTCOMES]})
    return {"resourceType": "Questionnaire", "id": f"pa-packet-{p['cpt']}-v{v['version']}", "meta": {"tag": [SYNTHETIC]},
            "url": canonical(p["cpt"]), "version": str(v["version"]), "name": f"PAPacket{p['cpt']}",
            "title": p["service"], "status": {"approved": "active", "draft": "draft"}.get(v["status"], "retired"),
            "experimental": True, "subjectType": ["Patient"], "date": v.get("approved_at") or v["created_at"],
            "publisher": "Chartproof (research demo, synthetic data only)", "description": p.get("note") or p["service"],
            "code": [{"system": CPT, "code": p["cpt"], "display": p["service"]}], "item": items}


def response(packet_id, policy, draft, review, patient_ref):
    """The packet as a QuestionnaireResponse. policy: the version the draft was judged under, with its version
    number. Each answer is the reviewer's, else Claude's (insufficient when its citations failed the check, as in
    the decision), with the records Claude cited that passed the check, Claude's reason and the reviewer's note.
    Completed once a reviewer approved the packet, in progress until then."""
    items, statuses = [], {}
    for c in policy["criteria"]:
        a, r = (draft.get("answers") or {}).get(c["id"]) or {}, review["answers"].get(c["id"])
        problems = a.get("problems") or ([] if a else ["no answer"])
        status = r["status"] if r else a.get("status") if not problems and a.get("status") in STATUSES else "insufficient"
        statuses[c["id"]] = status
        cited = [ref for ref in a.get("citations") or []
                 if not any(p.startswith("cited record") and p.endswith(f": {ref}") for p in problems)]
        why = " ".join(filter(None, [a.get("reason"), f"Reviewer {r['by']}: {r['note']}" if r and r["note"] else ""]))
        items.append({"linkId": c["id"], "text": c["question"], "item": [
            {"linkId": f"{c['id']}.answer", "text": "Answer", "answer": [{"valueCoding": coding(ANSWER, status)}]},
            *([{"linkId": f"{c['id']}.evidence", "text": "Records that support the answer",
                "answer": [{"valueReference": {"reference": ref}} for ref in cited]}] if cited else []),
            *([{"linkId": f"{c['id']}.reason", "text": "Why", "answer": [{"valueString": why}]}] if why else [])]})
    decision = review.get("decision")
    outcome = (decision or {}).get("outcome") or decide(statuses, policy["approve_if"])
    items.append({"linkId": "outcome", "text": outcome_text(policy),
                  "answer": [{"valueCoding": coding(OUTCOME, outcome)}]})
    reviewers = sorted({x["by"] for x in review["answers"].values()} | ({decision["by"]} if decision else set()))
    authored = (decision or {}).get("at") or draft.get("created")
    return {"resourceType": "QuestionnaireResponse", "meta": {"tag": [SYNTHETIC]},
            "identifier": {"system": "urn:pa-packet:draft", "value": draft["id"]},
            "basedOn": [{"reference": f"ServiceRequest/{packet_id}"}],
            "questionnaire": canonical(policy["cpt"], policy["version"]),
            "status": "completed" if decision and decision["action"] == "approve_packet" else "in-progress",
            "subject": {"reference": patient_ref}, **({"authored": authored} if authored else {}),
            "author": {"display": f"Drafted by {draft.get('model') or 'Chartproof'}"
                                  + (f", reviewed by {', '.join(reviewers)}" if reviewers else "")},
            "item": items}

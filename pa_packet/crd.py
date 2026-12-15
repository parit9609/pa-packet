"""A CRD-style check (Da Vinci Coverage Requirements Discovery): does this order need prior authorization from the
patient's insurer, before Claude drafts a packet for it?

The insurer is the one on the patient's newest claim (ExplanationOfBenefit.insurer) on or before the request date:
Synthea's patients have claims, not Coverage records. The answer comes from the first rule in
criteria/crd/pa_requirements.json that matches the insurer and the procedure code.

    yes      needed: Claude drafts the packet against the policy's questionnaire (dtr.py)
    no       not needed (self-pay, say): the app drafts only when a person says to draft anyway
    unknown  no insurer on file, or no rule for it: check the patient's plan; drafting is allowed

cds_hooks() shapes the answer as the reply a CRD service gives an EHR when an order is signed: a card, and the order
with the coverage-information extension. Shaped after CRD STU 2; not tested against its profiles (no Inferno run).
"""
import copy
import json
import urllib.parse
import uuid
from datetime import date
from pathlib import Path

from pa_packet import mcp_server

ROOT = Path(__file__).resolve().parent.parent
RULES = ROOT / "criteria" / "crd" / "pa_requirements.json"
COVERAGE_INFO = "http://hl7.org/fhir/us/davinci-crd/StructureDefinition/ext-coverage-information"
PA_NEEDED = {"yes": "auth-needed", "no": "no-auth", "unknown": "conditional"}  # CRD's codes


def rules():
    """The rules, checked: each needs payer, cpt (either may be *), pa_needed (yes or no), why and source."""
    found = json.loads(RULES.read_text(encoding="utf-8"))["rules"]
    for r in found:
        if r.get("pa_needed") not in ("yes", "no") or not all(r.get(k) for k in ("payer", "cpt", "why", "source")):
            raise ValueError(f"{RULES.name}: a rule needs payer, cpt, pa_needed (yes or no), why and source: {r}")
    return found


def insurer(sr):
    """The insurer on the patient's newest claim on or before the order's date, and that claim's date, or (None, None)."""
    q = urllib.parse.urlencode({"patient": sr["subject"]["reference"], "created": f"le{sr['authoredOn'][:10]}",
                                "_sort": "-created", "_count": 1, "_elements": "insurer,created"})
    eob = next((e["resource"] for e in mcp_server._get(f"ExplanationOfBenefit?{q}").get("entry", [])), {})
    name = (eob.get("insurer") or {}).get("display")
    return (name, eob.get("created", "")[:10]) if name else (None, None)


def check(sr, cpt):
    """Is prior authorization needed for this order (a ServiceRequest) of procedure cpt? A dict with pa_needed
    (yes, no or unknown), payer, cpt, why and, from the matching rule, source and reviewed_by."""
    payer, claim_date = insurer(sr)
    out = {"cpt": cpt, "payer": payer, "claim_date": claim_date}
    if payer is None:
        return out | {"pa_needed": "unknown", "why": "No insurer on file: the patient has no claims on or before the "
                                                     "request date. Check the patient's plan before drafting."}
    rule = next((r for r in rules() if r["payer"] in ("*", payer) and r["cpt"] in ("*", cpt)), None)
    if rule is None:
        return out | {"pa_needed": "unknown", "why": f"No rule for {payer} and procedure {cpt}. Check the insurer's "
                                                     "prior-authorization list."}
    return out | {"pa_needed": rule["pa_needed"], "why": rule["why"], "source": rule["source"],
                  "reviewed_by": rule.get("reviewed_by")}


def cds_hooks(sr, result, questionnaire, today=None):
    """The check as a CDS Hooks reply from a CRD service: one card for the person signing the order, and the order
    with the coverage-information extension. questionnaire: the canonical of the policy's Questionnaire (dtr.py)."""
    info = [{"url": "coverage", "valueReference": {"display": result["payer"] or "no insurer on file"}},
            {"url": "covered", "valueCode": "conditional"},  # covered when the packet meets the policy
            {"url": "pa-needed", "valueCode": PA_NEEDED[result["pa_needed"]]}]
    if result["pa_needed"] == "yes":
        info += [{"url": "doc-needed", "valueCode": "clinical"}, {"url": "questionnaire", "valueCanonical": questionnaire}]
    info += [{"url": "reason", "valueCodeableConcept": {"text": result["why"]}},
             {"url": "date", "valueDate": (today or date.today()).isoformat()},
             {"url": "coverage-assertion-id", "valueString": uuid.uuid4().hex}]
    order = copy.deepcopy(sr)
    order["extension"] = [e for e in order.get("extension", []) if e.get("url") != COVERAGE_INFO] + \
        [{"url": COVERAGE_INFO, "extension": info}]
    summary = {"yes": "Prior authorization needed", "no": "No prior authorization needed",
               "unknown": "Prior authorization: unknown"}[result["pa_needed"]]
    payer = f" ({result['payer']})" if result["payer"] else ""
    return {"cards": [{"uuid": str(uuid.uuid4()), "indicator": "info" if result["pa_needed"] != "unknown" else "warning",
                       "summary": (summary + payer)[:140],  # CDS Hooks: under 140 characters
                       "detail": result["why"] + (f" Reviewed by {result['reviewed_by']}." if result.get("reviewed_by") else ""),
                       "source": {"label": "Chartproof coverage check (demo rules, synthetic data)"}}],
            "systemActions": [{"type": "update", "description": "Coverage information for the order",
                               "resource": order}]}

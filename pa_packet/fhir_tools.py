"""Turn FHIR resources into short summaries the agent can read and cite. Standard library only."""
import base64
from datetime import date

SEARCHABLE = ("Condition", "Encounter", "MedicationRequest", "Procedure", "Observation",
              "DocumentReference", "ServiceRequest", "FamilyMemberHistory")


def day(value):
    return date.fromisoformat(value[:10]) if value else None


def days_before(request_day, value):
    """Whole days from value to the request date; None when there is no date."""
    d = day(value)
    return (request_day - d).days if d else None


def entered_in_error(resource):
    """Marked as a mistake: kept in the record's history, but not evidence."""
    codes = [c.get("code") for c in (resource.get("verificationStatus") or {}).get("coding", [])]
    return resource.get("status") == "entered-in-error" or "entered-in-error" in codes


def name(concept):
    if not concept:
        return None
    codings = concept.get("coding") or [{}]
    return concept.get("text") or codings[0].get("display")


def note_text(resource):
    return "\n".join(base64.b64decode(c["attachment"]["data"]).decode("utf-8", errors="replace")
                     for c in resource.get("content", []) if c.get("attachment", {}).get("data"))


def _dated(out, key, value, request_day):
    if value:
        out[key] = value[:10]
        out[f"{key}_days_before_request"] = days_before(request_day, value)


def _reasons(resource, condition_names):
    found = [name(c) for c in resource.get("reasonCode", [])]
    found += [f"{r['reference']} ({condition_names.get(r['reference'], 'not found')})"
              for r in resource.get("reasonReference", []) if "reference" in r]
    return found


def main_date(resource):
    """The date a record is sorted and filtered by."""
    return {
        "Condition": resource.get("onsetDateTime") or resource.get("recordedDate"),
        "Encounter": resource.get("period", {}).get("start"),
        "MedicationRequest": resource.get("authoredOn"),
        "Procedure": resource.get("performedDateTime") or resource.get("performedPeriod", {}).get("start"),
        "Observation": resource.get("effectiveDateTime") or resource.get("effectivePeriod", {}).get("start"),
        "DocumentReference": resource.get("date"),
        "ServiceRequest": resource.get("authoredOn"),
    }.get(resource["resourceType"])


def summarize(resource, request_day, condition_names):
    """Every field the policy questions can depend on, with days counted back from the request."""
    t = resource["resourceType"]
    out = {"id": f"{t}/{resource['id']}"}
    if t == "Condition":
        out["name"] = name(resource.get("code"))
        out["clinical_status"] = name(resource.get("clinicalStatus")) or \
            (resource.get("clinicalStatus", {}).get("coding") or [{}])[0].get("code")
        _dated(out, "onset", resource.get("onsetDateTime"), request_day)
        _dated(out, "abated", resource.get("abatementDateTime"), request_day)
        _dated(out, "recorded", resource.get("recordedDate"), request_day)
    elif t == "Encounter":
        cls = resource.get("class", {})
        out["type"] = name((resource.get("type") or [{}])[0])
        out["setting"] = cls.get("display") or cls.get("code")
        out["in_person"] = cls.get("code") != "VR"  # VR = virtual: phone or video
        _dated(out, "date", resource.get("period", {}).get("start"), request_day)
        out["reasons"] = _reasons(resource, condition_names)
    elif t == "MedicationRequest":
        out["name"] = name(resource.get("medicationCodeableConcept")) or \
            resource.get("medicationReference", {}).get("display")
        out["status"] = resource.get("status")
        _dated(out, "authored", resource.get("authoredOn"), request_day)
        out["dosage"] = [d.get("text") for d in resource.get("dosageInstruction", []) if d.get("text")]
        out["reasons"] = _reasons(resource, condition_names)
    elif t == "Procedure":
        out["name"] = name(resource.get("code"))
        out["status"] = resource.get("status")
        period = resource.get("performedPeriod", {})
        _dated(out, "start", resource.get("performedDateTime") or period.get("start"), request_day)
        _dated(out, "end", period.get("end"), request_day)
        out["reasons"] = _reasons(resource, condition_names)
    elif t == "Observation":
        out["name"] = name(resource.get("code"))
        q = resource.get("valueQuantity")
        out["value"] = f"{q.get('value')} {q.get('unit', '')}".strip() if q else \
            name(resource.get("valueCodeableConcept")) or resource.get("valueString")
        if resource.get("component"):
            out["components"] = [f"{name(c.get('code'))}: {c.get('valueQuantity', {}).get('value')} "
                                 f"{c.get('valueQuantity', {}).get('unit', '')}".strip()
                                 for c in resource["component"]]
        _dated(out, "date", main_date(resource), request_day)
    elif t == "DocumentReference":
        text = " ".join(note_text(resource).split())
        out["type"] = name(resource.get("type"))
        _dated(out, "date", resource.get("date"), request_day)
        out["encounter"] = [e.get("reference") for e in resource.get("context", {}).get("encounter", [])]
        out["preview"] = text[:160] + ("..." if len(text) > 160 else "")
    elif t == "ServiceRequest":
        out["name"] = name(resource.get("code"))
        out["status"] = resource.get("status")
        _dated(out, "authored", resource.get("authoredOn"), request_day)
        out["reasons"] = _reasons(resource, condition_names)
    elif t == "FamilyMemberHistory":
        out["relationship"] = name(resource.get("relationship"))
        out["conditions"] = [name(c.get("code")) for c in resource.get("condition", [])]
    return out

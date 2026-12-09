"""The app's chart forms as FHIR resources, and back. Every field is checked here before anything is written.
Standard library only."""
import base64
import copy
from datetime import date

SCT, RX, LOINC = "http://snomed.info/sct", "http://www.nlm.nih.gov/research/umls/rxnorm", "http://loinc.org"
CPT = "http://www.ama-assn.org/go/cpt"
CODES = {  # checked against tx.fhir.org and RxNav on 2026-12-07; the knee codes on 2026-12-08
    "low_back_pain": (SCT, "279039007", "Low back pain"),
    "sciatica": (SCT, "23056005", "Sciatica"),
    "urinary_incontinence": (SCT, "165232002", "Urinary incontinence"),
    "foot_drop": (SCT, "6077001", "Foot-drop"),
    "colon_cancer": (SCT, "93761005", "Primary malignant neoplasm of colon"),
    "lung_cancer": (SCT, "254637007", "Non-small cell lung cancer"),
    "osteoporosis": (SCT, "64859006", "Osteoporosis"),
    "knee_pain": (SCT, "30989003", "Knee pain"),
    "ankle_sprain": (SCT, "44465007", "Sprain of ankle"),
    "fever": (SCT, "386661006", "Fever"),
    "meniscus_tear": (SCT, "239720000", "Tear of meniscus of knee"),
    "acl_injury": (SCT, "444470001", "Injury of anterior cruciate ligament"),
    "knee_oa": (SCT, "239873007", "Osteoarthritis of knee"),
    "physical_therapy": (SCT, "91251008", "Physical therapy procedure"),
    "exercise_therapy": (SCT, "229065009", "Exercise therapy"),
    "knee_xray": (SCT, "74016001", "Radiologic examination of knee"),
    "symptom_visit": (SCT, "185345009", "Encounter for symptom"),
    "general_exam": (SCT, "162673000", "General examination of patient"),
    "ibuprofen": (RX, "197806", "ibuprofen 600 MG Oral Tablet"),
    "naproxen": (RX, "198014", "naproxen 500 MG Oral Tablet"),
    "acetaminophen": (RX, "198440", "acetaminophen 500 MG Oral Tablet"),
    "cyclobenzaprine": (RX, "828348", "cyclobenzaprine hydrochloride 10 MG Oral Tablet"),
    "body_temp": (LOINC, "8310-5", "Body temperature"),
    "heart_rate": (LOINC, "8867-4", "Heart rate"),
    "body_weight": (LOINC, "29463-7", "Body weight"),
    "progress_note": (LOINC, "11506-3", "Progress note"),
    "mri_lumbar": (CPT, "72148", "MRI lumbar spine without contrast"),  # these two: scripts/build_cases.py
    "mri_knee": (CPT, "73721", "MRI joint of lower extremity without contrast"),
}
DOSE = {"ibuprofen": "600 mg by mouth three times a day with food",
        "naproxen": "500 mg by mouth twice a day with food",
        "acetaminophen": "500 mg by mouth every 6 hours as needed",
        "cyclobenzaprine": "10 mg by mouth at bedtime"}
UNITS = {"body_temp": ("Cel", 30, 45), "heart_rate": ("/min", 20, 250), "body_weight": ("kg", 1, 400)}
CHOICES = {
    "Condition": ["low_back_pain", "sciatica", "urinary_incontinence", "foot_drop", "colon_cancer", "lung_cancer",
                  "osteoporosis", "knee_pain", "meniscus_tear", "acl_injury", "knee_oa", "ankle_sprain", "fever"],
    "Encounter": ["symptom_visit", "general_exam"],
    "MedicationRequest": ["ibuprofen", "naproxen", "acetaminophen", "cyclobenzaprine"],
    "Procedure": ["physical_therapy", "exercise_therapy", "knee_xray"],
    "Observation": ["body_temp", "heart_rate", "body_weight"],
}  # ServiceRequest: the services with an approved policy, passed to build
FREE_TEXT = ("Condition", "MedicationRequest", "Procedure")  # types that also accept "other" with a typed name
PREFIX = {"Condition": "cond", "Encounter": "enc", "MedicationRequest": "med", "Procedure": "proc",
          "Observation": "obs", "DocumentReference": "note", "ServiceRequest": "r", "Patient": "p"}
TAG = {"system": "urn:pa-packet", "code": "entered-in-app"}
SYNTHETIC = {"system": "urn:pa-packet", "code": "synthetic"}
SAMPLE = {"system": "urn:pa-packet", "code": "sample"}
TERMS = "http://terminology.hl7.org/CodeSystem"


class FormError(ValueError):
    """A form field is missing or wrong; the message says which, in plain words."""


def cc(key):
    system, code, display = CODES[key]
    return {"coding": [{"system": system, "code": code, "display": display}], "text": display}


def has_tag(resource, tag):
    return any(t.get("system") == tag["system"] and t.get("code") == tag["code"]
               for t in resource.get("meta", {}).get("tag", []))


def _text(form, field, label, limit, required=True):
    value = str(form.get(field) or "").strip()
    if required and not value:
        raise FormError(f"{label} is required.")
    if len(value) > limit:
        raise FormError(f"{label} is too long (at most {limit} characters).")
    if any(ord(ch) < 32 and ch not in "\n\t" for ch in value):
        raise FormError(f"{label} has characters that are not allowed.")
    return value


def _date(form, field, label, today, required=True):
    value = str(form.get(field) or "").strip()
    if not value:
        if required:
            raise FormError(f"{label} is required.")
        return None
    try:
        d = date.fromisoformat(value)
    except ValueError:
        raise FormError(f"{label} must be a date like 2026-11-21.") from None
    if d > today:
        raise FormError(f"{label} cannot be in the future.")
    if d.year < 1900:
        raise FormError(f"{label} is too far in the past.")
    return d.isoformat()


def _choice(form, field, label, options):
    value = form.get(field)
    if value not in options:
        raise FormError(f"Choose a {label.lower()} from the list.")
    return value


def _concept(rtype, form):
    code = form.get("code")
    if code == "other" and rtype in FREE_TEXT:
        return {"text": _text(form, "text", "Name", 120)}
    return cc(_choice(form, "code", "Type", CHOICES[rtype]))


def _ref(form, field, allowed, label):
    """An optional reference to one of this patient's own records."""
    value = form.get(field) or ""
    if not value:
        return None
    if value not in allowed:
        raise FormError(f"{label} must be one of this patient's records.")
    return {"reference": value}


def _not_before(later, earlier, later_label, earlier_label):
    if later and earlier and later < earlier:
        raise FormError(f"{later_label} cannot be before {earlier_label.lower()}.")


def build(rtype, rid, patient_ref, form, today, own, services=None):
    """A new version of record rid from a chart form. own: {"Condition": refs, "Encounter": refs} of the patient,
    for reasons and visits. services: {cpt: name} that a request may order."""
    base = {"resourceType": rtype, "id": rid, "meta": {"tag": [TAG]}, "subject": {"reference": patient_ref}}
    conditions, encounters = own.get("Condition", set()), own.get("Encounter", set())
    if rtype == "Condition":
        onset = _date(form, "onset", "Start date", today, required=False)
        abated = _date(form, "abated", "End date", today, required=False)
        recorded = _date(form, "recorded", "Recorded date", today)
        _not_before(abated, onset, "End date", "Start date")
        _not_before(recorded, onset, "Recorded date", "Start date")
        r = base | {"clinicalStatus": {"coding": [{"system": f"{TERMS}/condition-clinical",
                                                   "code": "resolved" if abated else "active"}]},
                    "verificationStatus": {"coding": [{"system": f"{TERMS}/condition-ver-status", "code": "confirmed"}]},
                    "category": [{"coding": [{"system": f"{TERMS}/condition-category", "code": "problem-list-item"}]}],
                    "code": _concept(rtype, form), "recordedDate": recorded}
        if onset:
            r["onsetDateTime"] = onset
        if abated:
            r["abatementDateTime"] = abated
    elif rtype == "Encounter":
        when = _date(form, "date", "Visit date", today)
        virtual = form.get("virtual") is True
        r = base | {"status": "finished",
                    "class": {"system": "http://terminology.hl7.org/CodeSystem/v3-ActCode",
                              "code": "VR" if virtual else "AMB", "display": "virtual" if virtual else "ambulatory"},
                    "type": [cc(_choice(form, "kind", "Visit type", CHOICES[rtype]))],
                    "period": {"start": when, "end": when}}
        if reason := _ref(form, "reason", conditions, "Reason"):
            r["reasonReference"] = [reason]
    elif rtype == "MedicationRequest":
        r = base | {"status": _choice(form, "status", "Status", ("active", "completed", "stopped")), "intent": "order",
                    "medicationCodeableConcept": _concept(rtype, form),
                    "authoredOn": _date(form, "date", "Prescribed date", today),
                    "dosageInstruction": [{"text": _text(form, "dose", "Dose", 200)}]}
        if reason := _ref(form, "reason", conditions, "Reason"):
            r["reasonReference"] = [reason]
    elif rtype == "Procedure":
        start = _date(form, "start", "Start date", today)
        end = _date(form, "end", "End date", today, required=False)
        _not_before(end, start, "End date", "Start date")
        r = base | {"status": "completed" if end else "in-progress", "code": _concept(rtype, form),
                    "performedPeriod": {"start": start} | ({"end": end} if end else {})}
        if reason := _ref(form, "reason", conditions, "Reason"):
            r["reasonReference"] = [reason]
    elif rtype == "Observation":
        key = _choice(form, "code", "Measurement", CHOICES[rtype])
        unit, low, high = UNITS[key]
        try:
            value = float(form.get("value"))
        except (TypeError, ValueError):
            raise FormError("Value must be a number.") from None
        if not low <= value <= high:
            raise FormError(f"Value must be between {low} and {high} {unit}.")
        r = base | {"status": "final",
                    "category": [{"coding": [{"system": f"{TERMS}/observation-category", "code": "vital-signs"}]}],
                    "code": cc(key), "effectiveDateTime": _date(form, "date", "Date", today),
                    "valueQuantity": {"value": value, "unit": unit, "system": "http://unitsofmeasure.org", "code": unit}}
        if visit := _ref(form, "encounter", encounters, "Visit"):
            r["encounter"] = visit
    elif rtype == "DocumentReference":
        when = _date(form, "date", "Note date", today)
        text = _text(form, "text", "Note text", 5000)
        r = base | {"status": "current", "type": cc("progress_note"), "date": f"{when}T12:00:00Z",  # FHIR: an instant
                    "content": [{"attachment": {"contentType": "text/plain",
                                                "data": base64.b64encode(text.encode()).decode()}}]}
        if visit := _ref(form, "encounter", encounters, "Visit"):
            r["context"] = {"encounter": [visit]}
    elif rtype == "ServiceRequest":
        cpt = _choice(form, "service", "Service", services or {})
        r = base | {"status": "active", "intent": "order",
                    "code": {"coding": [{"system": CPT, "code": cpt, "display": services[cpt]}], "text": services[cpt]},
                    "authoredOn": _date(form, "date", "Request date", today)}
        if reason := _ref(form, "reason", conditions, "Reason"):
            r["reasonReference"] = [reason]
    else:
        raise FormError(f"{rtype} records cannot be added in the app.")
    return r


def build_patient(pid, form, today):
    if form.get("synthetic") is not True:
        raise FormError("Tick the box to confirm this is a made-up patient. Never enter a real person.")
    return {"resourceType": "Patient", "id": pid, "meta": {"tag": [TAG, SYNTHETIC]},
            "name": [{"use": "official", "given": [_text(form, "given", "First name", 60)],
                      "family": _text(form, "family", "Last name", 60)}],
            "gender": _choice(form, "gender", "Sex", ("female", "male", "other", "unknown")),
            "birthDate": _date(form, "birth_date", "Birth date", today)}


def _key(concept):
    codes = {c.get("code") for c in (concept or {}).get("coding", [])}
    return next((k for k, (_, code, _) in CODES.items() if code in codes), None)


def to_form(r):
    """The form values that rebuild record r, for editing it."""
    t = r["resourceType"]
    ref = lambda field: ((r.get(field) or [{}])[0]).get("reference", "")  # noqa: E731
    concept = r.get("code") or r.get("medicationCodeableConcept")
    form = {"code": _key(concept) or "other", "text": "" if _key(concept) else (concept or {}).get("text", "")}
    if t == "Condition":
        form |= {"onset": r.get("onsetDateTime", "")[:10], "abated": r.get("abatementDateTime", "")[:10],
                 "recorded": r.get("recordedDate", "")[:10]}
    elif t == "Encounter":
        form = {"date": r["period"]["start"][:10], "virtual": r.get("class", {}).get("code") == "VR",
                "kind": _key((r.get("type") or [{}])[0]), "reason": ref("reasonReference")}
    elif t == "MedicationRequest":
        form |= {"dose": (r.get("dosageInstruction") or [{}])[0].get("text", ""), "date": r.get("authoredOn", "")[:10],
                 "status": r.get("status"), "reason": ref("reasonReference")}
    elif t == "Procedure":
        period = r.get("performedPeriod", {})
        form |= {"start": period.get("start", "")[:10], "end": period.get("end", "")[:10], "reason": ref("reasonReference")}
    elif t == "Observation":
        form = {"code": _key(concept), "value": r.get("valueQuantity", {}).get("value"),
                "date": r.get("effectiveDateTime", "")[:10], "encounter": r.get("encounter", {}).get("reference", "")}
    elif t == "DocumentReference":
        form = {"date": r.get("date", "")[:10], "encounter": ((r.get("context") or {}).get("encounter") or [{}])[0]
                .get("reference", ""), "text": "\n".join(base64.b64decode(c["attachment"]["data"]).decode()
                                                         for c in r.get("content", []) if c["attachment"].get("data"))}
    elif t == "ServiceRequest":
        form = {"service": (concept or {}).get("coding", [{}])[0].get("code"), "date": r.get("authoredOn", "")[:10],
                "reason": ref("reasonReference")}
    return form


def mark_entered_in_error(r):
    """A copy of r marked as entered in error: kept in the history, hidden from Claude."""
    r = copy.deepcopy(r)
    if r["resourceType"] == "Condition":
        r.pop("clinicalStatus", None)  # FHIR: an entered-in-error condition has no clinical status
        r["verificationStatus"] = {"coding": [{"system": f"{TERMS}/condition-ver-status", "code": "entered-in-error"}]}
    else:
        r["status"] = "entered-in-error"
    return r

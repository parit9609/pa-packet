"""Which Synthea patients can be used as a clean base: nothing in their history that could change a label."""
import base64
import json
from datetime import date

BAD_CONDITION = ("back pain", "chronic pain", "sciatica", "neoplasm", "cancer", "carcinoma", "malignan", "metasta",
                 "osteoporosis", "incontinence", "drug abuse", "misuses drugs", "opioid", "overdose", "transplant",
                 "end-stage renal", "sepsis", "septic", "fibromyalgia", "fracture", "scoliosis", "rheumatoid")
BAD_MED_EVER = ("oxycodone", "hydrocodone", "fentanyl", "codeine", "meperidine", "tramadol", "buprenorphine",
                "methotrexate", "tacrolimus")
BAD_MED_LAST_YEAR = ("ibuprofen", "naproxen", "acetaminophen")
BAD_PROC_LAST_YEAR = ("physical therapy", "rehabilitation", "occupational therapy", "dialysis")


def first_date(r, *fields):
    for f in fields:
        v = r.get(f)
        if isinstance(v, dict):
            v = v.get("start")
        if v:
            return date.fromisoformat(v[:10])
    return None


def problems_with_base(bundle, request):
    """Why this Synthea patient can't be a clean base, or [] if it can."""
    out = []
    for e in bundle["entry"]:
        r, t = e["resource"], e["resource"]["resourceType"]
        text = json.dumps(r.get("code") or r.get("medicationCodeableConcept") or {}).lower()
        if t == "DocumentReference":  # Synthea notes list the patient's current medicines
            text = " ".join(base64.b64decode(c["attachment"].get("data", "")).decode(errors="replace")
                            for c in r.get("content", [])).lower()
        when = first_date(r, "authoredOn", "performedPeriod", "performedDateTime", "effectiveDateTime", "date")
        recent = when is not None and (request - when).days <= 365
        if t == "Patient" and "deceasedDateTime" in r:
            out.append("deceased")
        elif t == "Condition" and any(w in text for w in BAD_CONDITION):
            out.append(text[:60])
        elif t in ("MedicationRequest", "Medication") and any(w in text for w in BAD_MED_EVER):
            out.append(text[:60])
        elif t == "MedicationRequest" and (recent or r.get("status") == "active") \
                and any(w in text for w in BAD_MED_LAST_YEAR):
            out.append(text[:60])
        elif t == "DocumentReference" and recent and any(w in text for w in BAD_MED_LAST_YEAR + BAD_PROC_LAST_YEAR):
            out.append("recent note mentions pain medicine or therapy")
        elif t == "DocumentReference" and when and (request - when).days <= 180 and "fever" in text:
            out.append("note in the last 6 months mentions fever")
        elif t == "Procedure" and recent and any(w in text for w in BAD_PROC_LAST_YEAR):
            out.append(text[:60])
        elif t == "Observation" and '"8310-5"' in text and when and (request - when).days <= 180 \
                and r.get("valueQuantity", {}).get("value", 0) >= 38:
            out.append("recent fever")
    return out

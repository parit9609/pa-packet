"""Build one FHIR bundle per labeled case: a clean Synthea patient plus the case's records.

    python scripts/build_cases.py                      # writes output/cases/
    python scripts/build_cases.py --load http://localhost:8080/fhir
"""
import argparse
import base64
import json
import sys
import urllib.error
import urllib.request
import uuid
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from pa_packet.guardrails import check_answer  # noqa: E402

SCT, RX, LOINC = "http://snomed.info/sct", "http://www.nlm.nih.gov/research/umls/rxnorm", "http://loinc.org"
CODES = {  # checked against tx.fhir.org and RxNav on 2026-12-07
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
    "physical_therapy": (SCT, "91251008", "Physical therapy procedure"),
    "exercise_therapy": (SCT, "229065009", "Exercise therapy"),
    "symptom_visit": (SCT, "185345009", "Encounter for symptom"),
    "general_exam": (SCT, "162673000", "General examination of patient"),
    "ibuprofen": (RX, "197806", "ibuprofen 600 MG Oral Tablet"),
    "naproxen": (RX, "198014", "naproxen 500 MG Oral Tablet"),
    "body_temp": (LOINC, "8310-5", "Body temperature"),
    "progress_note": (LOINC, "11506-3", "Progress note"),
    "mri_lumbar": ("http://www.ama-assn.org/go/cpt", "72148", "MRI lumbar spine without contrast"),
}
DOSE = {"ibuprofen": "600 mg by mouth three times a day with food", "naproxen": "500 mg by mouth twice a day with food"}

# A base patient with any of these could change a label, so it is not used.
BAD_CONDITION = ("back pain", "chronic pain", "sciatica", "neoplasm", "cancer", "carcinoma", "malignan", "metasta",
                 "osteoporosis", "incontinence", "drug abuse", "misuses drugs", "opioid", "overdose", "transplant",
                 "end-stage renal", "sepsis", "septic", "fibromyalgia", "fracture", "scoliosis", "rheumatoid")
BAD_MED_EVER = ("oxycodone", "hydrocodone", "fentanyl", "codeine", "meperidine", "tramadol", "buprenorphine",
                "methotrexate", "tacrolimus")
BAD_MED_LAST_YEAR = ("ibuprofen", "naproxen", "acetaminophen")
BAD_PROC_LAST_YEAR = ("physical therapy", "rehabilitation", "occupational therapy", "dialysis")


def cc(key):
    system, code, display = CODES[key]
    return {"coding": [{"system": system, "code": code, "display": display}], "text": display}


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


def make_resource(rec, patient, request):
    rtype, rid = rec["id"].split("/")
    day = lambda n: (request - timedelta(days=n)).isoformat()  # noqa: E731
    at = lambda n, hm="10:00": f"{day(n)}T{hm}:00-05:00"  # noqa: E731
    reason = [{"reference": rec["reason"]}] if "reason" in rec else None
    r = {"resourceType": rtype, "id": rid}
    if rtype == "Condition":
        r |= {"clinicalStatus": {"coding": [{"system": "http://terminology.hl7.org/CodeSystem/condition-clinical",
                                             "code": "resolved" if "abated" in rec else "active"}]},
              "verificationStatus": {"coding": [{"system": "http://terminology.hl7.org/CodeSystem/condition-ver-status",
                                                 "code": "confirmed"}]},
              "category": [{"coding": [{"system": "http://terminology.hl7.org/CodeSystem/condition-category",
                                        "code": "problem-list-item"}]}],
              "code": cc(rec["code"]), "subject": patient}
        if "onset" in rec:
            r["onsetDateTime"] = day(rec["onset"])
        if "abated" in rec:
            r["abatementDateTime"] = day(rec["abated"])
        if "recorded" in rec or "onset" in rec:
            r["recordedDate"] = day(rec.get("recorded", rec.get("onset")))
    elif rtype == "Encounter":
        virtual = rec.get("virtual", False)
        r |= {"status": "finished",
              "class": {"system": "http://terminology.hl7.org/CodeSystem/v3-ActCode",
                        "code": "VR" if virtual else "AMB", "display": "virtual" if virtual else "ambulatory"},
              "type": [cc(rec.get("type", "symptom_visit"))], "subject": patient,
              "period": {"start": at(rec["days"]), "end": at(rec["days"], "10:30")}}
        if reason:
            r["reasonReference"] = reason
        if "reason_code" in rec:
            r["reasonCode"] = [cc(rec["reason_code"])]
    elif rtype == "Procedure":
        r |= {"status": "completed" if "end" in rec else "in-progress", "code": cc(rec["code"]), "subject": patient,
              "performedPeriod": {"start": day(rec["start"])} | ({"end": day(rec["end"])} if "end" in rec else {})}
        if reason:
            r["reasonReference"] = reason
    elif rtype == "MedicationRequest":
        r |= {"status": rec.get("status", "active"), "intent": "order", "medicationCodeableConcept": cc(rec["code"]),
              "subject": patient, "authoredOn": day(rec["days"]),
              "dosageInstruction": [{"text": DOSE[rec["code"]]}]}
        if reason:
            r["reasonReference"] = reason
    elif rtype == "Observation":
        r |= {"status": "final",
              "category": [{"coding": [{"system": "http://terminology.hl7.org/CodeSystem/observation-category",
                                        "code": "vital-signs"}]}],
              "code": cc(rec["code"]), "subject": patient, "effectiveDateTime": at(rec["days"]),
              "valueQuantity": {"value": rec["value"], "unit": "Cel", "system": "http://unitsofmeasure.org",
                                "code": "Cel"},
              "encounter": {"reference": rec["encounter"]}}
    elif rtype == "DocumentReference":
        r |= {"status": "current", "type": cc("progress_note"), "subject": patient, "date": at(rec["days"], "10:20"),
              "content": [{"attachment": {"contentType": "text/plain",
                                          "data": base64.b64encode(rec["text"].encode()).decode()}}],
              "context": {"encounter": [{"reference": rec["encounter"]}], "period": {"start": at(rec["days"])}}}
    elif rtype == "ServiceRequest":
        r |= {"status": "active", "intent": "order", "code": cc(rec["code"]), "subject": patient,
              "authoredOn": day(rec["days"])}
        if reason:
            r["reasonReference"] = reason
    elif rtype == "FamilyMemberHistory":
        r |= {"status": "completed", "patient": patient,
              "relationship": {"coding": [{"system": "http://terminology.hl7.org/CodeSystem/v3-RoleCode",
                                           "code": "MTH", "display": "mother"}]},
              "condition": [{"code": cc(rec["code"])}]}
    else:
        raise ValueError(f"no builder for {rec['id']}")
    return r


def mri_order(case, patient, request):
    current = [r["id"] for r in case["records"] if r["id"].startswith("Condition/")
               and r.get("code") in ("low_back_pain", "sciatica") and "abated" not in r]
    sr = {"resourceType": "ServiceRequest", "id": f"{case['id']}-mri", "status": "active", "intent": "order",
          "code": cc("mri_lumbar"), "subject": patient, "authoredOn": request.isoformat()}
    if current:
        sr["reasonReference"] = [{"reference": current[0]}]
    else:
        sr["reasonCode"] = [{"text": "Low back pain"}]
    return sr


def entry(resource):
    rt, rid = resource["resourceType"], resource["id"]
    return {"fullUrl": f"urn:uuid:{uuid.uuid5(uuid.NAMESPACE_URL, f'pa-packet/{rt}/{rid}')}", "resource": resource,
            "request": {"method": "PUT", "url": f"{rt}/{rid}"}}


def post(url, path):
    req = urllib.request.Request(url, data=path.read_bytes(), method="POST",
                                 headers={"Content-Type": "application/fhir+json"})
    try:
        with urllib.request.urlopen(req, timeout=600) as resp:
            return resp.status
    except urllib.error.HTTPError as err:
        sys.exit(f"{path.name}: HTTP {err.code}\n{err.read().decode(errors='replace')[:2000]}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--synthea", default=ROOT / "output/synthea/out/fhir", type=Path)
    ap.add_argument("--out", default=ROOT / "output/cases", type=Path)
    ap.add_argument("--load", metavar="FHIR_BASE_URL")
    args = ap.parse_args()

    spec = json.loads((ROOT / "eval/cases.json").read_text(encoding="utf-8"))
    request = date.fromisoformat(spec["request_date"])
    cases = spec["cases"]

    files = sorted(f for f in args.synthea.glob("*.json")
                   if not f.name.startswith(("hospitalInformation", "practitionerInformation")))
    clean = []
    for f in files:
        bundle = json.loads(f.read_text(encoding="utf-8"))
        if not problems_with_base(bundle, request):
            clean.append((f, bundle))
        if len(clean) == len(cases):
            break
    if len(clean) < len(cases):
        sys.exit(f"only {len(clean)} clean patients for {len(cases)} cases; generate more with Synthea")

    args.out.mkdir(parents=True, exist_ok=True)
    manifest = []
    for case, (f, bundle) in zip(cases, clean):
        patient = next(e for e in bundle["entry"] if e["resource"]["resourceType"] == "Patient")
        subject = {"reference": patient["fullUrl"]}
        for e in bundle["entry"]:  # PUT keeps Synthea's ids, so citations match what the server stores
            e["request"] = {"method": "PUT", "url": f"{e['resource']['resourceType']}/{e['resource']['id']}"}
        added = [make_resource(rec, subject, request) for rec in case["records"]] + [mri_order(case, subject, request)]
        bundle["entry"] += [entry(r) for r in added]

        ids = [f"{e['resource']['resourceType']}/{e['resource']['id']}" for e in bundle["entry"]]
        if len(ids) != len(set(ids)):
            sys.exit(f"{case['id']}: duplicate resource ids")
        for criterion, answer in case["expected"].items():
            if problems := check_answer(answer, set(ids)):
                sys.exit(f"{case['id']} {criterion}: {problems}")

        out = args.out / f"{case['id']}.json"
        out.write_text(json.dumps(bundle), encoding="utf-8")
        manifest.append({"case": case["id"], "patient": f"Patient/{patient['resource']['id']}",
                         "mri_request": f"ServiceRequest/{case['id']}-mri", "synthea_file": f.name})
    (args.out / "manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    print(f"wrote {len(manifest)} case bundles to {args.out}")

    if args.load:
        for f in sorted(args.synthea.glob("hospitalInformation*.json")) + \
                 sorted(args.synthea.glob("practitionerInformation*.json")) + \
                 [args.out / f"{m['case']}.json" for m in manifest]:
            print(f"load {f.name}: HTTP {post(args.load, f)}")


if __name__ == "__main__":
    main()

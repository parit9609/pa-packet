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
from pa_packet.records import DOSE, cc  # noqa: E402
from pa_packet.synthea import problems_with_base  # noqa: E402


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


ORDERS = {"72148": ("mri_lumbar", ("low_back_pain", "sciatica"), "Low back pain"),  # cpt: code, reasons, fallback
          "73721": ("mri_knee", ("knee_pain", "meniscus_tear", "acl_injury"), "Knee pain")}
KNEE_WORDS = ("knee", "cruciate", "menisc", "patell")


def mri_order(case, cpt, patient, request):
    code, reasons, fallback = ORDERS[cpt]
    current = [r["id"] for r in case["records"] if r["id"].startswith("Condition/")
               and r.get("code") in reasons and "abated" not in r]
    sr = {"resourceType": "ServiceRequest", "id": f"{case['id']}-mri", "status": "active", "intent": "order",
          "code": cc(code), "subject": patient, "authoredOn": request.isoformat()}
    if current:
        sr["reasonReference"] = [{"reference": current[0]}]
    else:
        sr["reasonCode"] = [{"text": fallback}]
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
    cpt = {p: json.loads((ROOT / p).read_text(encoding="utf-8"))["cpt"]
           for p in {c.get("criteria", spec["criteria"]) for c in cases}}

    files = sorted(f for f in args.synthea.glob("*.json")
                   if not f.name.startswith(("hospitalInformation", "practitionerInformation")))
    pool = ((f, b) for f in files if not problems_with_base(b := json.loads(f.read_text(encoding="utf-8")), request))
    # Patients are taken in file order, so adding cases at the end never moves an earlier case to another patient.
    # shortcut: a patient the app already loaded as a sample is not skipped; check before loading new cases
    picked = []
    for case in cases:
        knee = cpt[case.get("criteria", spec["criteria"])] == "73721"  # a knee case also needs no knee history
        pick = next(((f, b) for f, b in pool if not knee or not any(w in json.dumps(b).lower() for w in KNEE_WORDS)),
                    None)
        if pick is None:
            sys.exit(f"only {len(picked)} clean patients for {len(cases)} cases; generate more with Synthea")
        picked.append(pick)

    args.out.mkdir(parents=True, exist_ok=True)
    manifest = []
    for case, (f, bundle) in zip(cases, picked, strict=True):
        patient = next(e for e in bundle["entry"] if e["resource"]["resourceType"] == "Patient")
        subject = {"reference": patient["fullUrl"]}
        for e in bundle["entry"]:  # PUT keeps Synthea's ids, so citations match what the server stores
            e["request"] = {"method": "PUT", "url": f"{e['resource']['resourceType']}/{e['resource']['id']}"}
        added = [make_resource(rec, subject, request) for rec in case["records"]] + \
                [mri_order(case, cpt[case.get("criteria", spec["criteria"])], subject, request)]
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

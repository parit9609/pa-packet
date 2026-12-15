"""Copy a made-up patient from a hospital record system's public test server into this app: Oracle Health's open
sandbox (no sign-in, test patients only). It shows the app and Claude's tools working on a real vendor's record
format. Read-only towards that server. The copy gets new IDs, is tagged synthetic and test-system, and cannot be
edited, like a Synthea sample patient. Standard library only.
"""
import json
import secrets
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from pa_packet import records

NAME = "Oracle Health open sandbox"
BASE = "https://fhir-open.cerner.com/r4/ec2458f2-1e24-41c8-b71b-0e701af7583d"
SOURCE = "urn:pa-packet:oracle-sandbox"  # identifier system: the patient's ID on the test server
TAG = {"system": "urn:pa-packet", "code": "test-system"}
TYPES = ("Condition", "Encounter", "Procedure", "MedicationRequest", "Observation", "DocumentReference")
# shortcut: the shared test server holds thousands of leftover records for some patients; the first 200 of each
# kind are copied. Raise it if a patient's chart looks cut short.
LIMIT = 200


class SandboxError(Exception):
    pass


def _get(path):
    url = path if path.startswith("https://") else f"{BASE}/{path}"
    if not url.startswith(BASE + "/"):  # next-page links must stay on the test server
        raise SandboxError("The test server sent a link to another site.")
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"Accept": "application/fhir+json"}),
                                    timeout=90) as resp:
            return json.load(resp)
    except urllib.error.HTTPError as err:
        if err.code == 404:
            return None
        raise SandboxError(f"The {NAME} refused the request ({err.code}).") from err
    except (urllib.error.URLError, TimeoutError) as err:
        raise SandboxError(f"Cannot reach the {NAME}; try again in a minute. ({getattr(err, 'reason', err)})") from err


def _name(p):
    n = (p.get("name") or [{}])[0]
    return n.get("text") or " ".join(n.get("given", []) + [n.get("family", "")]).strip()


def search(text):
    """Test patients whose name matches text: [{id, name, gender, birth_date}]."""
    bundle = _get("Patient?" + urllib.parse.urlencode({"name": text, "_count": 20})) or {}
    return [{"id": p["id"], "name": _name(p), "gender": p.get("gender"), "birth_date": p.get("birthDate")}
            for p in (e["resource"] for e in bundle.get("entry", [])) if p.get("resourceType") == "Patient"]


def _records(rtype, pid):
    found, url = [], f"{rtype}?" + urllib.parse.urlencode({"patient": pid, "_count": 100})
    while url and len(found) < LIMIT:
        bundle = _get(url) or {}
        found += [e["resource"] for e in bundle.get("entry", []) if e["resource"].get("resourceType") == rtype]
        url = next((link["url"] for link in bundle.get("link", []) if link["relation"] == "next"), None)
    return found[:LIMIT]


def _note_text(doc):
    """The note's plain text from the test server, or None (PDF and XML notes are not copied)."""
    for c in doc.get("content", []):
        a = c.get("attachment", {})
        if a.get("contentType", "").startswith("text/plain") and "/Binary/" in a.get("url", ""):
            binary = _get("Binary/" + urllib.parse.quote(a["url"].rsplit("/Binary/", 1)[1], safe="-.")) or {}
            if binary.get("data"):
                return binary["data"]
    return None


def fetch(pid):
    """The patient and their records, as the test server has them."""
    patient = _get(f"Patient/{urllib.parse.quote(pid, safe='')}")
    if not patient or patient.get("resourceType") != "Patient":
        raise SandboxError("No such patient on the test server.")
    with ThreadPoolExecutor(6) as pool:  # the test server is slow: up to half a minute for one search
        found = dict(zip(TYPES, pool.map(lambda t: _records(t, pid), TYPES), strict=True))
        docs = [d for d in found["DocumentReference"] if d.get("status") != "entered-in-error"]
        texts = dict(zip((d["id"] for d in docs), pool.map(_note_text, docs), strict=True))
    for d in found["DocumentReference"]:
        d["content"] = ([{"attachment": {"contentType": "text/plain", "data": texts[d["id"]]}}] if texts.get(d["id"])
                        else [{"attachment": {"title": "Not copied: only plain-text notes are copied"}}])
    return patient, [r for rs in found.values() for r in rs]


def convert(patient, found):
    """Local copies with new IDs. A reference to a copied record is pointed at the copy; any other reference
    (a doctor, a clinic, a record left on the test server) keeps only its display text."""
    new = {f"Patient/{patient['id']}": f"Patient/p-{secrets.token_hex(6)}"}
    new |= {f"{r['resourceType']}/{r['id']}": f"{r['resourceType']}/x-{secrets.token_hex(6)}" for r in found}

    def fix(obj):
        if isinstance(obj, list):
            return [fix(v) for v in obj]
        if not isinstance(obj, dict):
            return obj
        ref = obj.get("reference")
        if isinstance(ref, str) and not ref.startswith("#"):
            obj = {k: v for k, v in obj.items() if k != "reference"}
            if ref.removeprefix(BASE + "/") in new:
                obj["reference"] = new[ref.removeprefix(BASE + "/")]
            elif "display" not in obj:
                obj["display"] = ref
        return {k: fix(v) for k, v in obj.items()}

    out = []
    for r in [patient, *found]:
        local = fix({k: v for k, v in r.items() if k not in ("id", "meta", "text")})
        local["id"] = new[f"{r['resourceType']}/{r['id']}"].split("/")[1]
        local["meta"] = {"tag": [records.SYNTHETIC, TAG] if r is patient else [TAG]}
        if r is patient:
            local["identifier"] = [*local.get("identifier", []), {"system": SOURCE, "value": patient["id"]}]
        out.append(local)
    return out


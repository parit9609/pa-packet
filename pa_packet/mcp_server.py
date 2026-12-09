"""Read-only MCP server: lets Claude read a request's policy and one patient's FHIR records, and check its citations.

    python -m pa_packet.mcp_server          # stdio; FHIR_BASE_URL defaults to the local HAPI server (127.0.0.1:8080)
"""
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations

from pa_packet import policies
from pa_packet.fhir_tools import SEARCHABLE, day, days_before, entered_in_error, main_date, note_text, summarize
from pa_packet.guardrails import check_answer as guardrail

# 127.0.0.1, not localhost: on Windows localhost tries IPv6 first and each request takes ~2 s
FHIR = os.environ.get("FHIR_BASE_URL", "http://127.0.0.1:8080/fhir").rstrip("/")
REF = re.compile(r"^([A-Za-z]+)/([A-Za-z0-9\-.]{1,64})$")  # FHIR id rules; also keeps input out of the URL path
MAX_RESULTS = 200
READ_ONLY = ToolAnnotations(read_only_hint=True, open_world_hint=False)

server = MCPServer("pa-packet", instructions=(
    "Read-only access to synthetic patient records for prior authorization of an imaging request. "
    "Answer every criterion in the request's policy (get_policy) as met, not_met or insufficient, using only what "
    "these tools return. "
    "Cite record IDs exactly as returned. If the records do not settle a criterion, answer insufficient. "
    "Read a note in full with read_note before citing it. Run check_answer on every answer before reporting it. "
    "These tools cannot submit anything; a person approves every packet."))


def _get(path_or_url):
    url = path_or_url if path_or_url.startswith("http") else f"{FHIR}/{path_or_url}"
    # no-cache: HAPI otherwise reuses a search result for up to a minute and misses records just added
    headers = {"Accept": "application/fhir+json", "Cache-Control": "no-cache"}
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=60) as resp:
            return json.load(resp)
    except urllib.error.HTTPError:
        raise  # the server answered; callers decide what a 404 means
    except urllib.error.URLError as err:
        raise ToolError(f"cannot reach the FHIR server at {FHIR} ({err.reason}); "
                        "start it with: docker compose up -d fhir") from err


def _read(ref):
    """One resource by "Type/id", or None if the server has no such record."""
    if not REF.match(ref or ""):
        raise ToolError(f"not a record ID like 'Condition/abc-123': {ref!r}")
    try:
        return _get(ref)
    except urllib.error.HTTPError as err:
        if err.code in (404, 410):
            return None
        raise


def _search(resource_type, patient_ref, include_errors=False):
    """All of the patient's records of one type. Records entered in error are left out unless asked for."""
    found, url = [], f"{resource_type}?{urllib.parse.urlencode({'patient': patient_ref, '_count': 200})}"
    while url:  # follow every page so nothing is silently left out
        bundle = _get(url)
        found += [e["resource"] for e in bundle.get("entry", [])]
        url = next((link["url"] for link in bundle.get("link", []) if link["relation"] == "next"), None)
    return found if include_errors else [r for r in found if not entered_in_error(r)]


def request_policy(sr):
    """The approved policy for the service ordered (by CPT code), or None: then the order is not a
    prior-authorization request but evidence, such as a therapy referral."""
    return next((p for c in (sr.get("code") or {}).get("coding", []) if (p := policies.active(c.get("code")))), None)


def _request(request_id):
    sr = _read(request_id)
    policy = request_policy(sr) if sr and request_id.startswith("ServiceRequest/") else None
    if policy is None:
        raise ToolError(f"no prior-authorization request {request_id!r}; IDs look like 'ServiceRequest/c01-mri'")
    return sr, sr["subject"]["reference"], day(sr["authoredOn"]), policy


def _owner(resource):
    if resource["resourceType"] == "Patient":
        return f"Patient/{resource['id']}"
    return (resource.get("subject") or resource.get("patient") or {}).get("reference")


def _condition_names(patient_ref):
    return {f"Condition/{c['id']}": (c.get("code", {}).get("text")
                                     or (c.get("code", {}).get("coding") or [{}])[0].get("display"))
            for c in _search("Condition", patient_ref)}


@server.tool(annotations=READ_ONLY)
def get_policy(request_id: str) -> dict:
    """The coverage policy for the service on a request, e.g. 'ServiceRequest/c01-mri': the criteria to answer,
    what met / not_met / insufficient mean for each, and the approval rule. All day counts in it are counted back
    from the request date."""
    return _request(request_id)[3]


@server.tool(annotations=READ_ONLY)
def get_request(request_id: str) -> dict:
    """The order to review, e.g. 'ServiceRequest/c01-mri': its date (the request date every
    days_before_request is counted from), the patient, and how many records of each type the patient has."""
    sr, patient_ref, request_day, _ = _request(request_id)
    patient = _read(patient_ref) or {}
    out = summarize(sr, request_day, _condition_names(patient_ref))
    out |= {"request_date": request_day.isoformat(), "patient": patient_ref,
            "patient_gender": patient.get("gender"), "patient_birth_date": patient.get("birthDate"),
            "record_counts": {t: len(_search(t, patient_ref)) for t in SEARCHABLE}}
    return out


@server.tool(annotations=READ_ONLY)
def search_records(request_id: str, resource_type: str, within_days: int | None = None,
                   name_contains: str | None = None) -> dict:
    """List one type of the patient's records, newest first, as short summaries with their record IDs and
    days_before_request. resource_type is one of: Condition, Encounter, MedicationRequest, Procedure,
    Observation, DocumentReference, ServiceRequest, FamilyMemberHistory. within_days keeps records dated
    0 to N days before the request (Conditions by onset, or recorded date if no onset). name_contains keeps
    records whose summary contains that text, case ignored (e.g. 'temperature', 'back')."""
    if resource_type not in SEARCHABLE:
        raise ToolError(f"resource_type must be one of {', '.join(SEARCHABLE)}")
    _, patient_ref, request_day, _ = _request(request_id)
    names = _condition_names(patient_ref)
    rows = []
    for r in _search(resource_type, patient_ref):
        n = days_before(request_day, main_date(r))
        if within_days is not None and (n is None or not 0 <= n <= within_days):
            continue
        s = summarize(r, request_day, names)
        if name_contains and name_contains.lower() not in json.dumps(s).lower():
            continue
        rows.append((n if n is not None else 10**9, s))
    rows.sort(key=lambda x: x[0])
    out = {"request_date": request_day.isoformat(), "total": len(rows), "records": [s for _, s in rows[:MAX_RESULTS]]}
    if len(rows) > MAX_RESULTS:
        out["truncated"] = f"showing the newest {MAX_RESULTS}; narrow with within_days or name_contains"
    return out


@server.tool(annotations=READ_ONLY)
def read_note(request_id: str, note_id: str) -> dict:
    """The full text of one clinic note, e.g. 'DocumentReference/c01-n2', for the patient on this request."""
    _, patient_ref, request_day, _ = _request(request_id)
    note = _read(note_id)
    if (not note_id.startswith("DocumentReference/") or note is None or _owner(note) != patient_ref
            or entered_in_error(note)):
        raise ToolError(f"{note_id!r} is not a note of {patient_ref}")
    s = summarize(note, request_day, {})
    s.pop("preview")
    return s | {"text": note_text(note)}


@server.tool(annotations=READ_ONLY)
def check_answer(request_id: str, criterion_id: str, status: str, citations: list[str]) -> dict:
    """Check one answer before reporting it: the status must be met, not_met or insufficient; met and not_met
    need at least one citation; every cited record must exist and belong to this request's patient.
    Passing does not prove the records support the answer; that is the reviewer's job."""
    _, patient_ref, _, policy = _request(request_id)
    criteria = {c["id"] for c in policy["criteria"]}
    problems = [] if criterion_id in criteria else [f"unknown criterion: {criterion_id}"]
    existing = set()
    for c in citations:
        r = _read(c) if REF.match(c or "") else None
        if r is None:
            continue  # the guardrail reports it as not existing
        existing.add(c)
        if _owner(r) != patient_ref:
            problems.append(f"cited record is not in this patient's records: {c}")
        elif entered_in_error(r):
            problems.append(f"cited record was entered in error: {c}")
    problems += guardrail({"status": status, "citations": citations}, existing)
    return {"ok": not problems, "problems": problems}


if __name__ == "__main__":
    server.run()

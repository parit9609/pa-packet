"""Check every MCP tool output against every case in eval/cases.json, and that bad input is refused.

Needs the FHIR server running with the cases loaded (scripts/build_cases.py --load ...).

    .venv/Scripts/python scripts/check_mcp_server.py
"""
import asyncio
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from mcp import Client  # noqa: E402
from pa_packet import mcp_server  # noqa: E402

spec = json.loads((ROOT / "eval/cases.json").read_text(encoding="utf-8"))
manifest = {m["case"]: m for m in json.loads((ROOT / "output/cases/manifest.json").read_text())}
fails: list[str] = []


def check(ok, msg):
    if not ok:
        fails.append(msg)


async def call(client, tool, **args):
    res = await client.call_tool(tool, args)
    if res.is_error:
        return {"__error__": res.content[0].text}
    return json.loads(res.content[0].text)  # exactly what Claude reads


async def main():
    async with Client(mcp_server.server) as c:
        print("tools:", sorted(t.name for t in (await c.list_tools()).tools))
        check(len((await call(c, "get_policy", request_id="ServiceRequest/c01-mri"))["criteria"]) == 4, "policy criteria")
        n_records = n_answers = 0
        for case in spec["cases"]:
            cid, req = case["id"], f"ServiceRequest/{case['id']}-mri"
            r = await call(c, "get_request", request_id=req)
            check(r.get("request_date") == "2026-12-01", f"{cid} request date {r}")
            check(r.get("patient") == manifest[cid]["patient"], f"{cid} patient")
            listed = {}
            for t in {x["id"].split("/")[0] for x in case["records"]}:
                for s in (await call(c, "search_records", request_id=req, resource_type=t))["records"]:
                    listed[s["id"]] = s
            for rec in case["records"]:
                n_records += 1
                s = listed.get(rec["id"])
                if s is None:
                    check(False, f"{cid} {rec['id']} not listed")
                    continue
                for k in ("onset", "abated", "recorded", "start", "end"):
                    if k in rec:
                        check(s.get(f"{k}_days_before_request") == rec[k], f"{cid} {rec['id']} {k} {s}")
                if "days" in rec:
                    got = s.get("date_days_before_request", s.get("authored_days_before_request"))
                    check(got == rec["days"], f"{cid} {rec['id']} days {got} != {rec['days']}")
                if rec["id"].startswith("Encounter/"):
                    check(s["in_person"] == (not rec.get("virtual", False)), f"{cid} {rec['id']} in_person")
                if rec["id"].startswith("Condition/") and "onset" not in rec and "recorded" in rec:
                    check("onset" not in s, f"{cid} {rec['id']} invented onset")
                if rec["id"].startswith("DocumentReference/"):
                    note = await call(c, "read_note", request_id=req, note_id=rec["id"])
                    check(note.get("text") == rec["text"], f"{cid} {rec['id']} note text differs")
            for crit, ans in case["expected"].items():
                n_answers += 1
                res = await call(c, "check_answer", request_id=req, criterion_id=crit,
                                 status=ans["status"], citations=ans["citations"])
                check(res.get("ok") is True, f"{cid} {crit} {res}")
        print(f"checked {len(spec['cases'])} cases, {n_records} records, {n_answers} answers")

        other_patient = manifest["c02"]["patient"]
        for label, args in [
            ("made-up record", dict(criterion_id="pain_duration", status="met", citations=["Condition/c01-made-up"])),
            ("other patient's record", dict(criterion_id="pain_duration", status="met", citations=["Condition/c02-lbp"])),
            ("other patient", dict(criterion_id="red_flag", status="not_met", citations=[other_patient])),
            ("met without citation", dict(criterion_id="red_flag", status="met", citations=[])),
            ("bad status", dict(criterion_id="red_flag", status="probably", citations=["DocumentReference/c01-n2"])),
            ("unknown criterion", dict(criterion_id="age", status="insufficient", citations=[])),
        ]:
            res = await call(c, "check_answer", request_id="ServiceRequest/c01-mri", **args)
            check(res.get("ok") is False, f"not caught: {label} {res}")
            print(f"caught {label}: {res.get('problems')}")
        for label, tool, args in [
            ("other patient's note", "read_note", dict(request_id="ServiceRequest/c01-mri", note_id="DocumentReference/c02-n2")),
            ("not a request", "get_request", dict(request_id="Condition/c01-lbp")),
            ("a referral, not a prior-auth request", "get_policy", dict(request_id="ServiceRequest/c30-ptref")),
            ("type not allowed", "search_records", dict(request_id="ServiceRequest/c01-mri", resource_type="Claim")),
            ("injection-shaped id", "get_request", dict(request_id="ServiceRequest/../Patient")),
        ]:
            err = (await call(c, tool, **args)).get("__error__", "")
            check(err.startswith(f"Error executing tool {tool}: "), f"not refused with a reason: {label} {err!r}")
            print(f"refused {label}: {err}")
        hot = await call(c, "search_records", request_id="ServiceRequest/c16-mri", resource_type="Observation",
                         name_contains="temperature", within_days=30)
        check([s["value"] for s in hot["records"] if s["id"] == "Observation/c16-temp"] == ["38.9 Cel"], f"c16 temp {hot}")

        mcp_server.FHIR = "http://127.0.0.1:9/fhir"  # nothing listens here
        err = (await call(c, "get_request", request_id="ServiceRequest/c01-mri")).get("__error__", "")
        check("cannot reach the FHIR server" in err, f"server down not explained: {err!r}")
        print(f"server down: {err}")
    print("FAILURES:", len(fails))
    for f in fails[:30]:
        print(" -", f)
    sys.exit(1 if fails else 0)


asyncio.run(main())

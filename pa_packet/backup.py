"""Backups of everything the app keeps, one zip file each: every record on the FHIR server, the accounts and audit
log (app.db), the coverage policies, the test cases, and Claude's drafts and evaluation runs. The app makes one a
day by itself while it runs, and an admin can make one on the Backups page. The newest 14 are kept.

    .venv/Scripts/python -m pa_packet.backup                  # back up now
    .venv/Scripts/python -m pa_packet.backup list
    .venv/Scripts/python -m pa_packet.backup restore output/backups/backup-20261208-120000.zip

In Docker (docker-compose.yml) the accounts and audit log are in Postgres: a backup holds a pg_dump of them
(app/app.pgdump) in place of app.db, and a restore loads it back with pg_restore.

Restore is for a lost or broken setup; stop the app first. It backs up what is there now, puts the app's files
back as they were, and writes every record back to the FHIR server under its own ID. Only the newest version of
each record comes back, and records added after the backup stay. FHIR_BASE_URL picks the server, as for the app.
"""
import argparse
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading
import zipfile
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from pa_packet import agent, evaluation, mcp_server, policies

ROOT = Path(__file__).resolve().parent.parent
DIR = Path(os.environ.get("PA_BACKUP_DIR") or ROOT / "output" / "backups")
KEEP = 14
DAY = 24 * 3600
# records that others point at go back first, so fewer batches have to wait for a later one
FIRST = ("Organization", "Location", "Practitioner", "PractitionerRole", "Medication", "Patient", "Encounter")
LOCK = threading.Lock()


class BackupError(Exception):
    pass


def _postgres(db):
    """True when db is a postgresql:// URL (Docker), False for the SQLite file."""
    return str(db).startswith(("postgresql://", "postgres://"))


def _pg(tool, db, *args):
    """Run pg_dump or pg_restore on the database at the URL db."""
    try:
        subprocess.run([tool, "--dbname", db, "--no-owner", *args], check=True, capture_output=True, text=True,
                       timeout=600)
    except FileNotFoundError:
        raise BackupError(f"{tool} is not installed (it comes with the Docker image).") from None
    except subprocess.CalledProcessError as err:
        raise BackupError(f"{tool} failed: {err.stderr.strip()[-300:]}") from None


def _files():
    """The app's own files besides app.db: {name in the zip: path}."""
    return {"policies": policies.DIR, "runs": agent.RUNS, "test_cases.json": evaluation.APP}


def record_counts():
    """{resource type: number of records} for every type the FHIR server holds."""
    cap = mcp_server._get("metadata")
    counts = {}
    for rtype in sorted(r["type"] for rest in cap.get("rest", []) for r in rest.get("resource", [])):
        if n := mcp_server._get(f"{rtype}?_summary=count").get("total"):
            counts[rtype] = n
    return counts


def all_records(rtype):
    """Every record of one type. Offset pages sorted by ID: HAPI 9's own next-page links fail on large searches."""
    found = []
    while True:
        page = [e["resource"] for e in mcp_server._get(f"{rtype}?_count=1000&_offset={len(found)}&_sort=_id").get("entry", [])]
        found += page
        if len(page) < 1000:
            return found


def info(path):
    with zipfile.ZipFile(path) as z:
        meta = json.loads(z.read("backup.json"))
    return meta | {"file": path.name, "size": path.stat().st_size}


def _newest_first():
    return sorted(DIR.glob("backup-*.zip"), key=lambda p: p.stat().st_mtime, reverse=True) if DIR.exists() else []


def backups():
    """Every backup, newest first."""
    return [info(p) for p in _newest_first()]


def age():
    """Seconds since the newest backup, or None when there is none."""
    newest = next(iter(_newest_first()), None)
    return datetime.now().timestamp() - newest.stat().st_mtime if newest else None


def make(db, by, prune=True):
    """Back up now and return the backup's info. by: who asked ("automatic" for the daily one)."""
    if not LOCK.acquire(blocking=False):
        raise BackupError("A backup is already running. Try again in a minute.")
    try:
        DIR.mkdir(parents=True, exist_ok=True)
        stamp, n = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S"), 1
        path = DIR / f"backup-{stamp}.zip"
        while path.exists():  # two in one second (the safety backup of a restore): never overwrite one
            n += 1
            path = DIR / f"backup-{stamp}-{n}.zip"
        part = path.with_suffix(".part")
        try:
            # shortcut: records changed while the backup runs (seconds) may be caught half-way; back up when quiet
            with zipfile.ZipFile(part, "w", zipfile.ZIP_DEFLATED) as z:
                counts = {}
                for rtype in record_counts():
                    found = all_records(rtype)
                    z.writestr(f"fhir/{rtype}.ndjson", "\n".join(json.dumps(r, separators=(",", ":")) for r in found))
                    counts[rtype] = len(found)
                if _postgres(db):
                    with tempfile.TemporaryDirectory() as tmp:  # pg_dump reads one consistent snapshot
                        _pg("pg_dump", db, "--format=custom", "--file", str(Path(tmp) / "app.pgdump"))
                        z.write(Path(tmp) / "app.pgdump", "app/app.pgdump")
                elif Path(db).exists():
                    with tempfile.TemporaryDirectory() as tmp:  # SQLite's own copy stays consistent while the app writes
                        copy = Path(tmp) / "app.db"
                        with closing(sqlite3.connect(db)) as src, closing(sqlite3.connect(copy)) as dst:
                            src.backup(dst)
                        z.write(copy, "app/app.db")
                for name, src in _files().items():
                    if src.is_file():
                        z.write(src, f"app/{name}")
                    elif src.is_dir():
                        for f in sorted(p for p in src.rglob("*") if p.is_file()):
                            z.write(f, f"app/{name}/{f.relative_to(src).as_posix()}")
                z.writestr("backup.json", json.dumps({
                    "created": datetime.now(timezone.utc).isoformat(timespec="seconds"), "by": by,
                    "fhir": mcp_server.FHIR, "records": counts, "total_records": sum(counts.values())}))
            os.replace(part, path)
        finally:
            part.unlink(missing_ok=True)
        if prune:
            for old in _newest_first()[KEEP:]:
                old.unlink()
        return info(path)
    finally:
        LOCK.release()


def _patient_of(obj):
    """The first "Patient/..." a record points at, or None."""
    if isinstance(obj, dict):
        if isinstance(ref := obj.get("reference"), str) and ref.startswith("Patient/"):
            return ref
        obj = obj.values()
    elif not isinstance(obj, list):
        return None
    return next((p for v in obj if (p := _patient_of(v))), None)


def batches(resources, size=500):
    """Transaction batches: records of no patient first, in chunks; then each patient with all their records in one,
    since those can point at each other both ways (a visit for a condition that was found at that visit)."""
    shared, by_patient = [], {}
    for r in resources:
        patient = f"Patient/{r['id']}" if r["resourceType"] == "Patient" else _patient_of(r)
        (by_patient.setdefault(patient, []) if patient else shared).append(r)
    return [shared[i:i + size] for i in range(0, len(shared), size)] + list(by_patient.values())


def put_all(groups, send):
    """Write every record under its own ID, one transaction per batch. A batch that points at a record still to
    come fails as a whole; it is tried again after the others, until a round makes no progress."""
    pending, error = list(groups), None
    while pending:
        failed = []
        for batch in pending:
            try:
                send("POST", "", {"resourceType": "Bundle", "type": "transaction", "entry": [
                    {"resource": r, "request": {"method": "PUT", "url": f"{r['resourceType']}/{r['id']}"}} for r in batch]})
            except mcp_server.ToolError as err:
                failed.append(batch)
                error = err
        if len(failed) == len(pending):
            raise BackupError(f"{sum(map(len, failed))} records could not be restored. Last error: {error}")
        pending = failed
    return sum(map(len, groups))


def records_in(z):
    """The FHIR records in an open backup zip, in the order they go back."""
    types = sorted((n[5:-7] for n in z.namelist() if n.startswith("fhir/")),
                   key=lambda t: (FIRST.index(t) if t in FIRST else len(FIRST), t == "Provenance", t))
    return [json.loads(line) for t in types for line in z.read(f"fhir/{t}.ndjson").decode().splitlines() if line]


def restore(path, db):
    """Put the app's files and the FHIR records back as they were in the backup at path."""
    from pa_packet.web import fhir_send
    database = "app.pgdump" if _postgres(db) else "app.db"
    targets = {database: db if _postgres(db) else Path(db)} | _files()
    with zipfile.ZipFile(path) as z:
        names = [n for n in z.namelist() if not n.endswith("/")]
        for n in names:  # nothing may land outside the app's own files (a hand-made zip could try "../")
            top = n.split("/")[1] if n.startswith("app/") else None
            if top in {"app.db", "app.pgdump"} - {database}:
                raise BackupError(f"This backup's accounts and audit log are in {top}, from the "
                                  f"{'SQLite' if top == 'app.db' else 'Docker (Postgres)'} setup; restore it there.")
            if ".." in n.split("/") or not (n == "backup.json" or n.startswith("fhir/") or top in targets):
                raise BackupError(f"Not a PA-Packet backup: it holds {n}.")
        safety = make(db, "before restore", prune=False)
        for name, target in targets.items():  # what is there now is in the safety backup
            if name == database:
                continue
            if target.is_dir():
                shutil.rmtree(target)
            elif target.exists():
                target.unlink()
        for n in (n for n in names if n.startswith("app/")):
            top, _, rest = n[4:].partition("/")
            if top == "app.pgdump":  # drops and remakes the tables, the audit log's triggers with them, in one transaction
                with tempfile.TemporaryDirectory() as tmp:
                    (Path(tmp) / "app.pgdump").write_bytes(z.read(n))
                    _pg("pg_restore", db, "--clean", "--if-exists", "--single-transaction", str(Path(tmp) / "app.pgdump"))
                continue
            if top == "app.db":  # copied page by page into the existing file, so the audit log's triggers stay
                with tempfile.TemporaryDirectory() as tmp:
                    (Path(tmp) / "app.db").write_bytes(z.read(n))
                    with closing(sqlite3.connect(Path(tmp) / "app.db")) as src, closing(sqlite3.connect(db)) as dst:
                        src.backup(dst)
                continue
            dest = targets[top] / rest if rest else targets[top]
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(z.read(n))
        restored = put_all(batches(records_in(z)), fhir_send)
    return {"records": restored, "safety_backup": safety["file"]}


def main():
    ap = argparse.ArgumentParser(description="Back up or restore PA-Packet")
    sub = ap.add_subparsers(dest="command")
    sub.add_parser("list", help="list the backups, newest first")
    r = sub.add_parser("restore", help="put a backup back; stop the app first")
    r.add_argument("file", type=Path)
    r.add_argument("--yes", action="store_true", help="do not ask first")
    args = ap.parse_args()
    from pa_packet import web
    web.init_db()
    if args.command == "list":
        for b in backups():
            print(f"{b['file']}  {b['created']}  {b['total_records']} records  {b['size'] // 1024} KB  by {b['by']}")
    elif args.command == "restore":
        if not args.yes and input(f"Restore {args.file.name} to {mcp_server.FHIR} and output/? Stop the app first. "
                                  "Type yes: ").strip().lower() != "yes":
            sys.exit("not restored")
        result = restore(args.file, web.DATABASE_URL or web.DB)
        web.log(None, "backup_restored", file=args.file.name, records=result["records"], safety=result["safety_backup"])
        print(f"restored {result['records']} records; what was there before is in {result['safety_backup']}")
    else:
        b = make(web.DATABASE_URL or web.DB, "command line")
        web.log(None, "backup_made", file=b["file"], records=b["total_records"], by="command line")
        print(f"saved {DIR / b['file']}: {b['total_records']} records, {b['size'] // 1024} KB")


if __name__ == "__main__":
    main()

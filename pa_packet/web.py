"""The PA-Packet app: landing page, sign-in, patients and their charts, prior-authorization requests, Claude's
draft packets, human review, coverage policies, test cases and evaluation runs, user admin with two-step sign-in,
daily backups, patients copied from a hospital test system, and an append-only audit log. Review state is rebuilt from the audit log, so nothing changes without a record. Only this app writes
records; Claude's tools stay read-only.

    .venv/Scripts/python -m pa_packet.web adduser alice    # create an admin account or reset its password
    .venv/Scripts/python -m pa_packet.web                  # serves http://127.0.0.1:8000
"""
import argparse
import getpass
import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from contextlib import asynccontextmanager, closing
from datetime import date, datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path

import psycopg
import pyotp
from psycopg.rows import dict_row
from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.exceptions import HTTPException
from starlette.middleware import Middleware
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from pa_packet import agent, backup, evaluation, mcp_server, policies, records, sandbox
from pa_packet.fhir_tools import SEARCHABLE, day, entered_in_error, main_date, name, note_text, summarize
from pa_packet.packet import decide
from pa_packet.synthea import problems_with_base

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"
DB = ROOT / "output" / "app.db"  # SQLite, when the app runs on its own (no DATABASE_URL)
DATABASE_URL = os.environ.get("DATABASE_URL")  # postgresql://... in Docker (docker-compose.yml)
SYNTHEA = ROOT / "output" / "synthea" / "out" / "fhir"
MANIFEST = ROOT / "output" / "cases" / "manifest.json"
COOKIE = "pa_session"
SESSION_SECONDS = 8 * 3600
IDLE_SECONDS = 30 * 60  # a session also ends after 30 minutes without a request
USERNAME = re.compile(r"[a-z0-9_.-]{2,32}")
FHIR_ID = re.compile(r"[A-Za-z0-9\-.]{1,64}")
STATUSES = ("met", "not_met", "insufficient")
ROLES = ("admin", "staff", "reviewer", "viewer")
CAN = {"edit_chart": {"admin", "staff"}, "draft": {"admin", "staff", "reviewer"},
       "review": {"admin", "reviewer"},  # also labels test cases
       "edit_policy": {"admin", "reviewer"}, "approve_policy": {"admin"}, "run_eval": {"admin", "reviewer"},
       "manage_users": {"admin"}, "backup": {"admin"}}
CHART_CHANGES = ("add_record", "edit_record", "remove_record")
CHART_ACTIONS = CHART_CHANGES + ("create_patient", "load_sample_patient", "import_test_patient", "create_request")
# Test-case patients are locked: changing their charts would make the evaluation meaningless.
FILE_TEST_PATIENTS = {m["patient"] for m in json.loads(MANIFEST.read_text())} if MANIFEST.exists() else set()
LEGACY_POLICY = {"cpt": "72148", "version": 1}  # drafts from before policies had versions: all lumbar MRI, version 1

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (username TEXT PRIMARY KEY, salt BLOB NOT NULL, hash BLOB NOT NULL,
    role TEXT NOT NULL DEFAULT 'viewer', must_change INTEGER NOT NULL DEFAULT 0, disabled INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS sessions (token_hash TEXT PRIMARY KEY, username TEXT NOT NULL, expires REAL NOT NULL,
    last_seen REAL NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS audit (id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT NOT NULL, username TEXT,
    action TEXT NOT NULL, case_id TEXT, detail TEXT NOT NULL);
CREATE TRIGGER IF NOT EXISTS audit_no_update BEFORE UPDATE ON audit
    BEGIN SELECT RAISE(ABORT, 'the audit log is append-only'); END;
CREATE TRIGGER IF NOT EXISTS audit_no_delete BEFORE DELETE ON audit
    BEGIN SELECT RAISE(ABORT, 'the audit log is append-only'); END;
"""
PG_SCHEMA = """
CREATE TABLE IF NOT EXISTS users (username TEXT PRIMARY KEY, salt BYTEA NOT NULL, hash BYTEA NOT NULL,
    role TEXT NOT NULL DEFAULT 'viewer', must_change INTEGER NOT NULL DEFAULT 0, disabled INTEGER NOT NULL DEFAULT 0,
    totp_secret TEXT, totp_pending TEXT, totp_last INTEGER NOT NULL DEFAULT 0, totp_required INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS sessions (token_hash TEXT PRIMARY KEY, username TEXT NOT NULL,
    expires DOUBLE PRECISION NOT NULL, last_seen DOUBLE PRECISION NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS audit (id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY, at TEXT NOT NULL, username TEXT,
    action TEXT NOT NULL, case_id TEXT, detail TEXT NOT NULL);
CREATE OR REPLACE FUNCTION audit_append_only() RETURNS trigger LANGUAGE plpgsql AS
    $$ BEGIN RAISE EXCEPTION 'the audit log is append-only'; END $$;
CREATE OR REPLACE TRIGGER audit_no_change BEFORE UPDATE OR DELETE ON audit
    FOR EACH ROW EXECUTE FUNCTION audit_append_only();
CREATE OR REPLACE TRIGGER audit_no_truncate BEFORE TRUNCATE ON audit
    FOR EACH STATEMENT EXECUTE FUNCTION audit_append_only();
"""


# ---------- storage ----------

def query(sql, params=()):
    """Rows as dicts. The SQL is written for SQLite; for Postgres its ? placeholders and json_extract(col, '$.key')
    become %s and (col::json ->> 'key') here."""
    if DATABASE_URL:
        sql = re.sub(r"json_extract\((\w+), '\$\.(\w+)'\)", r"(\1::json ->> '\2')", sql.replace("?", "%s"))
        # shortcut: one connection per query (a few ms on the Docker network); add psycopg_pool if the app gets busy
        with psycopg.connect(DATABASE_URL, row_factory=dict_row) as con:
            cur = con.execute(sql, params or None)  # None: a script of several statements is allowed
            return cur.fetchall() if cur.description else []
    with closing(sqlite3.connect(DB, timeout=10)) as con, con:
        con.row_factory = sqlite3.Row
        return [dict(r) for r in con.execute(sql, params)]


def init_db():
    if DATABASE_URL:  # a new Postgres database gets every column at once; the steps below are SQLite's history
        query(PG_SCHEMA)
        return
    DB.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(DB)) as con, con:
        con.executescript(SCHEMA)
        cols = {r[1] for r in con.execute("PRAGMA table_info(users)")}
        if "role" not in cols:  # accounts from before roles stay viewers until an admin (or adduser) promotes them
            con.execute("ALTER TABLE users ADD COLUMN role TEXT NOT NULL DEFAULT 'viewer'")
            if con.execute("SELECT 1 FROM users LIMIT 1").fetchone():
                print("Accounts from before roles are viewers now. Make an admin with: "
                      "python -m pa_packet.web adduser NAME", file=sys.stderr)
        for col, kind in (("must_change", "INTEGER NOT NULL DEFAULT 0"), ("disabled", "INTEGER NOT NULL DEFAULT 0"),
                          ("totp_secret", "TEXT"), ("totp_pending", "TEXT"), ("totp_last", "INTEGER NOT NULL DEFAULT 0"),
                          ("totp_required", "INTEGER NOT NULL DEFAULT 0")):
            if col not in cols:  # two-step sign-in: the app's secret, one being set up, the last code used, required
                con.execute(f"ALTER TABLE users ADD COLUMN {col} {kind}")
        if "last_seen" not in {r[1] for r in con.execute("PRAGMA table_info(sessions)")}:  # older sessions: sign in again
            con.execute("ALTER TABLE sessions ADD COLUMN last_seen REAL NOT NULL DEFAULT 0")


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def log(username, action, case_id=None, **detail):
    query("INSERT INTO audit (at, username, action, case_id, detail) VALUES (?, ?, ?, ?, ?)",
          (now(), username, action, case_id, json.dumps(detail)))


def password_hash(password, salt):
    return hashlib.scrypt(password.encode(), salt=salt, n=2 ** 14, r=8, p=1)


def token_hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


def session_user(request):
    """The signed-in user, or None once the session is 8 hours old or has been idle for 30 minutes. A page that
    polls while Claude works (a queued packet, a running evaluation) keeps its session alive until the work ends."""
    token = request.cookies.get(COOKIE)
    if not token:
        return None
    t, now_ = token_hash(token), time.time()
    rows = query("SELECT u.username, u.role, u.must_change, CAST(u.totp_secret IS NOT NULL AS INTEGER) AS two_step, "
                 "u.totp_required AS two_step_required FROM sessions s JOIN users u ON u.username = s.username "
                 "WHERE s.token_hash = ? AND s.expires > ? AND s.last_seen > ? AND u.disabled = 0",
                 (t, now_, now_ - IDLE_SECONDS))
    if rows:  # at most one write a minute per session
        query("UPDATE sessions SET last_seen = ? WHERE token_hash = ? AND last_seen < ?", (now_, t, now_ - 60))
    return rows[0] if rows else None


def set_password(username, password, must_change, keep_token=None):
    """New password; every other session of the account is signed out."""
    salt = secrets.token_bytes(16)
    query("UPDATE users SET salt = ?, hash = ?, must_change = ? WHERE username = ?",
          (salt, password_hash(password, salt), int(must_change), username))
    query("DELETE FROM sessions WHERE username = ? AND token_hash != ?",
          (username, token_hash(keep_token) if keep_token else ""))


def password_ok(username, password):
    row = query("SELECT salt, hash FROM users WHERE username = ?", (username,))[0]
    return hmac.compare_digest(password_hash(str(password or ""), row["salt"]), row["hash"])


def too_many_failures(username):
    since = (datetime.now(timezone.utc) - timedelta(minutes=15)).isoformat(timespec="seconds")
    return query("SELECT COUNT(*) AS n FROM audit WHERE action = 'login_failed' AND username = ? AND at > ?",
                 (username, since))[0]["n"] >= 5


def totp(secret, step):
    """The 6-digit code of a 30-second time step, as authenticator apps make it (RFC 6238, by pyotp)."""
    return pyotp.TOTP(secret).generate_otp(step)


def totp_step(secret, code, last_step):
    """The time step a code belongs to, or None. 30 seconds either side of now count, for clock drift; a code that
    was used once (its step is not after last_step) does not work again."""
    code = re.sub(r"\s", "", str(code or ""))
    if not re.fullmatch(r"[0-9]{6}", code):
        return None
    now_step = int(time.time()) // 30
    return next((s for s in (now_step - 1, now_step, now_step + 1)
                 if s > last_step and pyotp.utils.strings_equal(totp(secret, s), code)), None)


def active_admins():
    return query("SELECT COUNT(*) AS n FROM users WHERE role = 'admin' AND disabled = 0")[0]["n"]


# ---------- FHIR ----------

def fhir_send(method, path, body):
    req = urllib.request.Request(f"{mcp_server.FHIR}/{path}" if path else mcp_server.FHIR, method=method,
                                 data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/fhir+json", "Accept": "application/fhir+json"})
    try:
        with urllib.request.urlopen(req, timeout=600) as resp:
            return json.load(resp)
    except urllib.error.HTTPError as err:
        text = err.read().decode(errors="replace")
        try:
            text = "; ".join(i.get("diagnostics", "") for i in json.loads(text).get("issue", []))
        except ValueError:
            pass
        raise mcp_server.ToolError(f"the FHIR server refused the change: {text[:300]}") from err
    except urllib.error.URLError as err:
        raise mcp_server.ToolError(f"cannot reach the FHIR server at {mcp_server.FHIR} ({err.reason}); "
                                   "start it with: docker compose up -d fhir") from err


def fhir_put(resource):
    return fhir_send("PUT", f"{resource['resourceType']}/{resource['id']}", resource)


def fhir_search(path):
    found, url = [], path
    while url:
        bundle = mcp_server._get(url)
        found += [e["resource"] for e in bundle.get("entry", [])]
        url = next((link["url"] for link in bundle.get("link", []) if link["relation"] == "next"), None)
    return found


def locked_patients():
    return FILE_TEST_PATIENTS | {c["patient"] for c in evaluation.app_cases()}


def patient_view(p, locked=None):
    ref = f"Patient/{p['id']}"
    locked = ref in (locked_patients() if locked is None else locked)
    n = (p.get("name") or [{}])[0]
    kind = ("test case" if locked else "sample" if records.has_tag(p, records.SAMPLE)
            else "test system" if records.has_tag(p, sandbox.TAG)
            else "created in app" if records.has_tag(p, records.TAG) else "other")
    return {"id": p["id"], "ref": ref, "name": " ".join(n.get("given", [])[:1] + [n.get("family", "")]).strip(),
            "gender": p.get("gender"), "birth_date": p.get("birthDate"), "kind": kind, "locked": locked}


def all_requests():
    """Every prior-authorization request (an order whose service has an approved policy) that was not entered in
    error, with its patient."""
    found = fhir_search("ServiceRequest?" + urllib.parse.urlencode({"_include": "ServiceRequest:subject", "_count": 200}))
    patients = {f"Patient/{r['id']}": r for r in found if r["resourceType"] == "Patient"}
    return [(r, patients.get(r.get("subject", {}).get("reference"))) for r in found
            if r["resourceType"] == "ServiceRequest" and mcp_server.request_policy(r) and not entered_in_error(r)]


def active_services():
    """{cpt: service name} for every service with an approved policy: what a new request may order."""
    return {cpt: p["service"] for cpt in policies.services() if (p := policies.active(cpt))}


def packet_patient(packet_id):
    sr = mcp_server._read(f"ServiceRequest/{packet_id}")
    return sr["subject"]["reference"] if sr else None


@lru_cache(maxsize=1)
def clean_synthea_files():
    """Synthea patients with nothing in their history that could confuse a back-pain packet (slow the first time)."""
    files = sorted(f for f in SYNTHEA.glob("*.json")
                   if not f.name.startswith(("hospitalInformation", "practitionerInformation")))
    return [f for f in files if not problems_with_base(json.loads(f.read_text(encoding="utf-8")), date.today())]


# ---------- drafts, reviews and the Claude queue ----------

def current_draft(packet_id):
    """The newest saved agent result for the packet, skipping runs where Claude itself failed. A draft asked for
    from the packet page (run "app") wins over evaluation runs, so running the evaluation never resets a review."""
    paths = agent.RUNS.glob(f"*/{packet_id}.json")
    for path in sorted(paths, key=lambda p: (p.parent.name == "app", p.stat().st_mtime), reverse=True):
        raw = path.read_bytes()
        result = json.loads(raw)
        if result.get("error_kind") != "claude":
            return result | {"id": hashlib.sha256(raw).hexdigest()[:12], "run": path.parent.name}
    return None


def review_state(events, draft):
    """Fold the audit events for one packet into the review of its current draft."""
    answers, decision = {}, None
    for e in events:
        d = json.loads(e["detail"])
        if not draft or d.get("draft") != draft["id"]:
            continue
        if e["action"] == "review_answer":
            answers[d["criterion"]] = {"status": d["status"], "note": d.get("note", ""), "by": e["username"], "at": e["at"]}
        elif e["action"] in ("approve_packet", "send_back_packet"):
            decision = {"action": e["action"], "note": d.get("note", ""), "outcome": d.get("outcome"),
                        "by": e["username"], "at": e["at"]}
    return {"answers": answers, "decision": decision}


def status_label(draft, review):
    if not draft:
        return "no_draft"
    if review["decision"]:
        return "approved" if review["decision"]["action"] == "approve_packet" else "sent_back"
    return "in_review" if review["answers"] else "not_reviewed"


def packet_events(packet_id):
    return query("SELECT * FROM audit WHERE case_id = ? ORDER BY id", (packet_id,))


def chart_changed_since(patient_ref, when):
    t = query("SELECT MAX(at) AS t FROM audit WHERE action IN (?, ?, ?) AND json_extract(detail, '$.patient') = ?",
              (*CHART_CHANGES, patient_ref))[0]["t"]
    return bool(t and when and t > when)


def draft_policy(draft):
    """The policy version a draft was judged under, with its version number."""
    used = draft.get("policy") or LEGACY_POLICY
    v = policies.get(used["cpt"], used["version"])
    return v["policy"] | {"version": v["version"]} if v else None


def staleness(draft, patient_ref):
    """Why a draft may no longer be approved, or None."""
    if not draft:
        return None
    if chart_changed_since(patient_ref, draft.get("created")):
        return "The chart changed after Claude drafted this packet."
    used = draft.get("policy") or LEGACY_POLICY
    now = policies.active(used["cpt"])
    if now and now["version"] != used["version"]:
        return (f"Version {now['version']} of the policy was approved after Claude drafted this packet "
                f"under version {used['version']}.")
    return None


def test_case_of(packet_id):
    return next((c for c in evaluation.all_cases() if evaluation.packet_of(c) == packet_id), None)


QUEUE_LOCK = threading.Lock()
QUEUE: list[tuple[str, str]] = []  # [(packet_id, username)] waiting for Claude
CURRENT: dict[str, str] = {}  # {"id": packet_id} while Claude drafts it
WORKER = {"thread": None}


def queue_state(packet_id):
    with QUEUE_LOCK:
        if CURRENT.get("id") == packet_id:
            return {"state": "drafting"}
        waiting = [q[0] for q in QUEUE]
        if packet_id in waiting:
            return {"state": "queued", "ahead": waiting.index(packet_id) + bool(CURRENT)}
    return None


def enqueue(packet_id, username):
    """Claude drafts one packet at a time, in the order asked, which keeps plan usage predictable."""
    with QUEUE_LOCK:
        if CURRENT.get("id") == packet_id or any(q[0] == packet_id for q in QUEUE):
            return False
        log(username, "run_agent", packet_id, model=agent.DEFAULT_MODEL)
        QUEUE.append((packet_id, username))
        if WORKER["thread"] is None:
            WORKER["thread"] = threading.Thread(target=_drain, daemon=True)
            WORKER["thread"].start()
    return True


def _drain():
    while True:
        with QUEUE_LOCK:
            if not QUEUE:
                CURRENT.clear()
                WORKER["thread"] = None
                return
            packet_id, username = QUEUE.pop(0)
            CURRENT["id"] = packet_id
        try:
            r = agent.run_case(f"ServiceRequest/{packet_id}", "app")
            log(username, "agent_finished", packet_id, decision=r.get("decision"), error=r.get("error"))
        except Exception as err:  # noqa: BLE001 - recorded, so people see why there is no new draft
            log(username, "agent_finished", packet_id, error=f"{type(err).__name__}: {err}")


# ---------- HTTP plumbing ----------

def error(message, status):
    return JSONResponse({"error": message}, status_code=status)


class RateLimit:
    """At most `limit` requests per key in each `window` seconds. Counted in this process's memory with the standard
    library only, so the counts reset when the app restarts."""

    def __init__(self, limit, window=60):
        self.limit, self.window, self.counts, self.lock = limit, window, {}, threading.Lock()

    def allow(self, key):
        now_ = time.monotonic()
        with self.lock:
            if len(self.counts) > 10_000:  # forget finished windows, so many addresses cannot fill memory
                self.counts = {k: v for k, v in self.counts.items() if now_ - v[0] < self.window}
            start, n = self.counts.get(key, (now_, 0))
            if now_ - start >= self.window:
                start, n = now_, 0
            if n >= self.limit:
                return False
            self.counts[key] = (start, n + 1)
            return True


# Sign-in attempts a minute from one address, on top of the 5-failures lock per account. Behind a proxy on this
# machine, uvicorn takes the address from X-Forwarded-For; every visitor of one proxy may then share an address.
LOGIN_LIMIT = RateLimit(20)
WRITE_LIMIT = RateLimit(120)  # changes (POSTs) a minute by one signed-in user


async def json_body(request):
    try:
        body = await request.json()
    except ValueError:
        body = None
    return body if isinstance(body, dict) else {}


def api(path, fn, perm=None, method="GET"):
    """A JSON endpoint. The role check runs on the server for every call; the work runs off the event loop."""
    async def endpoint(request):
        user = request.state.user
        if perm and (not user or user["role"] not in CAN[perm]):
            return error("Your role is not allowed to do this.", 403)
        args = (request, await json_body(request)) if method == "POST" else (request,)
        result = await run_in_threadpool(fn, *args)
        return result if isinstance(result, JSONResponse) else JSONResponse(result)
    return Route(path, endpoint, methods=[method])


class Guard(BaseHTTPMiddleware):
    """Signed-in users only for /api, a new password first after a reset, JSON-only writes (with the SameSite
    cookie this blocks cross-site form posts), rate limits on sign-in and writes, and security headers on every
    response."""

    async def dispatch(self, request, call_next):
        path = request.url.path
        if path.startswith("/api/"):
            if request.method == "POST" and not request.headers.get("content-type", "").startswith("application/json"):
                return error("send JSON", 415)
            if path == "/api/login" and not LOGIN_LIMIT.allow(request.client.host if request.client else ""):
                return error("Too many sign-in attempts from your address. Wait a minute and try again.", 429)
            user = request.state.user = session_user(request)
            if path != "/api/login":
                if not user:
                    return error("sign in first", 401)
                if user["must_change"] and path not in ("/api/me", "/api/account/password", "/api/logout"):
                    return error("Choose a new password first.", 403)
                if user["two_step_required"] and not user["two_step"] and not (
                        path in ("/api/me", "/api/logout") or path.startswith("/api/account/")):
                    return error("Set up two-step sign-in first (My account).", 403)
                if request.method == "POST" and not WRITE_LIMIT.allow(user["username"]):
                    return error("Too many changes in a short time. Wait a minute and try again.", 429)
        response = await call_next(request)
        response.headers.update({
            "Content-Security-Policy": "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
            "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer", "Cache-Control": "no-store"})
        return response


def page(name):
    def endpoint(request):
        if name == "app.html" and not session_user(request):
            return RedirectResponse("/login", 303)
        if name == "login.html" and session_user(request):
            return RedirectResponse("/app", 303)
        return FileResponse(WEB / name)
    return endpoint


# ---------- accounts ----------

def login(request, body):
    username, password = str(body.get("username", "")).strip().lower()[:64], str(body.get("password", ""))
    if too_many_failures(username):
        return error("Too many failed attempts. Wait 15 minutes and try again.", 429)
    rows = query("SELECT salt, hash, role, must_change, disabled, totp_secret, totp_last FROM users WHERE username = ?",
                 (username,))
    salt, stored = (rows[0]["salt"], rows[0]["hash"]) if rows else (b"\0" * 16, b"")
    if not (hmac.compare_digest(password_hash(password, salt), stored) and rows):  # hash anyway: same timing
        log(username, "login_failed")
        return error("Wrong username or password.", 401)
    if rows[0]["disabled"]:
        log(username, "login_failed", reason="account disabled")
        return error("This account is disabled. Ask an admin.", 403)
    if rows[0]["totp_secret"]:
        if not str(body.get("code") or "").strip():
            return JSONResponse({"error": "Enter the 6-digit code from your authenticator app.", "need_code": True}, 401)
        step = totp_step(rows[0]["totp_secret"], body["code"], rows[0]["totp_last"])
        # RETURNING: of two sign-ins racing with the same code, only one moves totp_last forward
        if step is None or not query("UPDATE users SET totp_last = ? WHERE username = ? AND totp_last < ? RETURNING 1",
                                     (step, username, step)):
            log(username, "login_failed", reason="wrong two-step code")
            return JSONResponse({"error": "Wrong or used code. Enter the newest code from your app.", "need_code": True}, 401)
    token, now_ = secrets.token_urlsafe(32), time.time()
    query("DELETE FROM sessions WHERE expires < ? OR last_seen < ?", (now_, now_ - IDLE_SECONDS))
    query("INSERT INTO sessions (token_hash, username, expires, last_seen) VALUES (?, ?, ?, ?)",
          (token_hash(token), username, now_ + SESSION_SECONDS, now_))
    log(username, "login")
    response = JSONResponse({"username": username, "role": rows[0]["role"], "must_change": bool(rows[0]["must_change"])})
    response.set_cookie(COOKIE, token, max_age=SESSION_SECONDS, httponly=True, samesite="strict", path="/",
                        secure=over_tls(request))
    return response


def over_tls(request):
    """True when the browser reached the app over HTTPS: uvicorn serving TLS itself, or a proxy on this machine
    (uvicorn trusts X-Forwarded-Proto from 127.0.0.1 only) saying it did. Plain http://127.0.0.1 gets no Secure flag,
    so local sign-in keeps working."""
    return request.url.scheme == "https"


def logout(request, body):
    query("DELETE FROM sessions WHERE token_hash = ?", (token_hash(request.cookies.get(COOKIE, "")),))
    log(request.state.user["username"], "logout")
    response = JSONResponse({"ok": True})
    response.delete_cookie(COOKIE, path="/", secure=over_tls(request), httponly=True, samesite="strict")
    return response


def me(request):
    u = request.state.user
    return {"username": u["username"], "role": u["role"], "must_change": bool(u["must_change"]),
            "two_step": bool(u["two_step"]), "two_step_required": bool(u["two_step_required"]),
            "can": sorted(p for p, roles in CAN.items() if u["role"] in roles)}


def change_password(request, body):
    username = request.state.user["username"]
    current, new = str(body.get("current", "")), str(body.get("new", ""))
    if not password_ok(username, current):
        return error("Your current password is wrong.", 400)
    if len(new) < 10 or new == current:
        return error("The new password needs 10 or more characters and must differ from the current one.", 400)
    set_password(username, new, False, keep_token=request.cookies.get(COOKIE))
    log(username, "password_changed")
    return {"ok": True}


def start_two_step(request, body):
    """A new secret for the person's authenticator app. It is used only after confirm_two_step."""
    username = request.state.user["username"]
    if too_many_failures(username):
        return error("Too many failed attempts. Wait 15 minutes and try again.", 429)
    if not password_ok(username, body.get("password")):
        log(username, "login_failed", reason="wrong password at two-step setup")
        return error("Your password is wrong.", 400)
    secret = pyotp.random_base32()  # 160 bits, base32, like the secrets made before pyotp: those keep working
    query("UPDATE users SET totp_pending = ? WHERE username = ?", (secret, username))
    uri = "otpauth://totp/" + urllib.parse.quote(f"PA-Packet:{username}") + "?" + urllib.parse.urlencode(
        {"secret": secret, "issuer": "PA-Packet"})
    return {"secret": secret, "uri": uri}


def confirm_two_step(request, body):
    username = request.state.user["username"]
    pending = query("SELECT totp_pending FROM users WHERE username = ?", (username,))[0]["totp_pending"]
    if not pending:
        return error("No setup is waiting. Start again.", 409)
    step = totp_step(pending, body.get("code"), 0)
    if step is None:
        return error("That code does not match. Check the key was typed exactly and the phone's clock is right.", 400)
    query("UPDATE users SET totp_secret = totp_pending, totp_pending = NULL, totp_last = ? WHERE username = ?",
          (step, username))
    query("DELETE FROM sessions WHERE username = ? AND token_hash != ?", (username, token_hash(request.cookies.get(COOKIE, ""))))
    log(username, "two_step_on")
    return {"ok": True}


def stop_two_step(request, body):
    username = request.state.user["username"]
    if request.state.user["two_step_required"]:
        return error("An admin requires two-step sign-in for your account.", 403)
    if too_many_failures(username):
        return error("Too many failed attempts. Wait 15 minutes and try again.", 429)
    row = query("SELECT totp_secret, totp_last FROM users WHERE username = ?", (username,))[0]
    if not row["totp_secret"]:
        return error("Two-step sign-in is already off.", 409)
    if not password_ok(username, body.get("password")) or totp_step(row["totp_secret"], body.get("code"), row["totp_last"]) is None:
        log(username, "login_failed", reason="wrong password or code when turning two-step off")
        return error("The password or the code is wrong.", 400)
    query("UPDATE users SET totp_secret = NULL, totp_pending = NULL WHERE username = ?", (username,))
    log(username, "two_step_off")
    return {"ok": True}


def list_users(request):
    return {"users": query("SELECT username, role, must_change, disabled, CAST(totp_secret IS NOT NULL AS INTEGER) AS two_step, "
                           "totp_required AS two_step_required FROM users ORDER BY username")}


def add_user(request, body):
    username, role = str(body.get("username", "")).strip().lower(), body.get("role")
    if not USERNAME.fullmatch(username):
        return error("Username: 2 to 32 of a-z, 0-9, _ . -", 400)
    if role not in ROLES:
        return error("Choose a role.", 400)
    if query("SELECT 1 FROM users WHERE username = ?", (username,)):
        return error("That username is taken.", 409)
    temp, salt = secrets.token_urlsafe(9), secrets.token_bytes(16)
    query("INSERT INTO users (username, salt, hash, role, must_change) VALUES (?, ?, ?, ?, 1)",
          (username, salt, password_hash(temp, salt), role))
    log(request.state.user["username"], "user_added", user=username, role=role)
    return {"username": username, "temp_password": temp}


def update_user(request, body):
    admin, username, action = request.state.user["username"], request.path_params["username"], body.get("action")
    rows = query("SELECT role, disabled FROM users WHERE username = ?", (username,))
    if not rows:
        return error("No such user.", 404)
    was_admin = rows[0]["role"] == "admin" and not rows[0]["disabled"]
    if action in ("role", "disable") and username == admin:
        return error("You cannot change your own role or disable yourself.", 400)
    if action == "role":
        role = body.get("role")
        if role not in ROLES:
            return error("Choose a role.", 400)
        if was_admin and role != "admin" and active_admins() == 1:
            return error("Keep at least one admin.", 400)
        query("UPDATE users SET role = ? WHERE username = ?", (role, username))
        log(admin, "role_changed", user=username, **{"from": rows[0]["role"], "to": role})
    elif action == "disable":
        if was_admin and active_admins() == 1:
            return error("Keep at least one admin.", 400)
        query("UPDATE users SET disabled = 1 WHERE username = ?", (username,))
        query("DELETE FROM sessions WHERE username = ?", (username,))
        log(admin, "user_disabled", user=username)
    elif action == "enable":
        query("UPDATE users SET disabled = 0 WHERE username = ?", (username,))
        log(admin, "user_enabled", user=username)
    elif action == "reset_password":
        temp = secrets.token_urlsafe(9)
        set_password(username, temp, True)
        log(admin, "password_reset", user=username)
        return {"temp_password": temp}
    elif action in ("require_two_step", "allow_without_two_step"):
        query("UPDATE users SET totp_required = ? WHERE username = ?", (int(action == "require_two_step"), username))
        log(admin, "two_step_required" if action == "require_two_step" else "two_step_not_required", user=username)
    elif action == "reset_two_step":  # a lost phone: the person sets up the app again at their next sign-in
        if username == admin:
            return error("Turn your own two-step sign-in off on My account.", 400)
        query("UPDATE users SET totp_secret = NULL, totp_pending = NULL WHERE username = ?", (username,))
        query("DELETE FROM sessions WHERE username = ?", (username,))
        log(admin, "two_step_reset", user=username)
    else:
        return error("unknown action", 400)
    return {"ok": True}


# ---------- patients and charts ----------

def options(request):
    return {"choices": {t: [[k, records.CODES[k][2]] for k in keys] for t, keys in records.CHOICES.items()},
            "services": [[cpt, name] for cpt, name in active_services().items()],
            "doses": records.DOSE, "units": {k: v[0] for k, v in records.UNITS.items()},
            "today": date.today().isoformat()}


def list_patients(request):
    params = {"_count": 200, "_sort": "family"}
    if q := request.query_params.get("q", "").strip()[:60]:
        params["name"] = q
    locked = locked_patients()
    return {"patients": [patient_view(p, locked) for p in fhir_search("Patient?" + urllib.parse.urlencode(params))]}


def create_patient(request, body):
    pid = f"p-{secrets.token_hex(6)}"
    try:
        p = records.build_patient(pid, body, date.today())
    except records.FormError as err:
        return error(str(err), 400)
    fhir_put(p)
    log(request.state.user["username"], "create_patient", patient=f"Patient/{pid}")
    return patient_view(p)


SAMPLE_LOCK = threading.Lock()


def load_sample_patient(request, body):
    with SAMPLE_LOCK:  # two clicks must not load the same patient twice
        if not SYNTHEA.exists():
            return error("No Synthea output found; see the README to generate it.", 409)
        for f in clean_synthea_files():
            bundle = json.loads(f.read_text(encoding="utf-8"))
            p = next(e["resource"] for e in bundle["entry"] if e["resource"]["resourceType"] == "Patient")
            if mcp_server._read(f"Patient/{p['id']}") is None:
                break
        else:
            return error("Every sample patient is already loaded.", 409)
        p.setdefault("meta", {}).setdefault("tag", []).extend([records.SYNTHETIC, records.SAMPLE])
        for e in bundle["entry"]:  # PUT keeps Synthea's ids
            e["request"] = {"method": "PUT", "url": f"{e['resource']['resourceType']}/{e['resource']['id']}"}
        fhir_send("POST", "", bundle)
    log(request.state.user["username"], "load_sample_patient", patient=f"Patient/{p['id']}", source=f.name)
    return patient_view(p)


def search_test_system(request):
    q = request.query_params.get("q", "").strip()
    if not re.fullmatch(r"[A-Za-z][A-Za-z '-]{1,39}", q):
        return error("Type at least 2 letters of a name.", 400)
    try:
        return {"patients": sandbox.search(q), "source": sandbox.NAME}
    except sandbox.SandboxError as err:
        return error(str(err), 502)


TEST_SYSTEM_LOCK = threading.Lock()


def import_test_patient(request, body):
    source_id = str(body.get("id", ""))
    if not re.fullmatch(r"[A-Za-z0-9\-.]{1,64}", source_id):
        return error("Choose a patient.", 400)
    with TEST_SYSTEM_LOCK:  # two clicks must not copy the same patient twice
        if found := fhir_search("Patient?" + urllib.parse.urlencode({"identifier": f"{sandbox.SOURCE}|{source_id}"})):
            return error(f"This patient was copied before: {patient_view(found[0])['name']}.", 409)
        try:
            patient, found = sandbox.fetch(source_id)
        except sandbox.SandboxError as err:
            return error(str(err), 502)
        local = sandbox.convert(patient, found)
        fhir_send("POST", "", {"resourceType": "Bundle", "type": "transaction", "entry": [
            {"resource": r, "request": {"method": "PUT", "url": f"{r['resourceType']}/{r['id']}"}} for r in local]})
    log(request.state.user["username"], "import_test_patient", patient=f"Patient/{local[0]['id']}",
        source=f"{sandbox.NAME} Patient/{source_id}", records=len(local) - 1)
    return patient_view(local[0])


def get_patient(request):
    pid = request.path_params["pid"]
    p = mcp_server._read(f"Patient/{pid}") if FHIR_ID.fullmatch(pid) else None
    if p is None:
        return error("No such patient.", 404)
    view, ref, today = patient_view(p), f"Patient/{pid}", date.today()
    names = mcp_server._condition_names(ref)
    sections = {}
    for t in SEARCHABLE:
        rows = []
        for r in sorted(mcp_server._search(t, ref, include_errors=True), key=lambda r: main_date(r) or "", reverse=True):
            if t == "ServiceRequest" and not mcp_server.request_policy(r):
                continue  # shortcut: other orders (a therapy referral) are not shown; add a section if staff need them
            removed = entered_in_error(r)
            editable = (t in records.PREFIX and t != "ServiceRequest" and records.has_tag(r, records.TAG)
                        and not removed and not view["locked"])
            rows.append({"summary": summarize(r, today, names), "removed": removed, "editable": editable,
                         "form": records.to_form(r) if editable else None})
        sections[t] = rows
    events, ids = {}, [row["summary"]["id"].split("/")[1] for row in sections["ServiceRequest"]]
    for e in (query("SELECT * FROM audit WHERE case_id IN (%s) ORDER BY id" % ",".join("?" * len(ids)), ids)
              if ids else []):  # Postgres refuses an empty IN ()
        events.setdefault(e["case_id"], []).append(e)
    requests = []
    for row in sections["ServiceRequest"]:
        rid = row["summary"]["id"].split("/")[1]
        draft = current_draft(rid)
        requests.append(row["summary"] | {"packet": rid, "removed": row["removed"], "draft_decision": (draft or {}).get("decision"),
                                          "status": status_label(draft, review_state(events.get(rid, []), draft))})
    return {"patient": view, "sections": sections, "requests": requests}


def writable_patient(request):
    """The patient whose chart is being changed, or an error response."""
    pid = request.path_params["pid"]
    p = mcp_server._read(f"Patient/{pid}") if FHIR_ID.fullmatch(pid) else None
    if p is None:
        return None, error("No such patient.", 404)
    if f"Patient/{pid}" in locked_patients():
        return None, error("Test-case patients are locked so the evaluation stays valid.", 403)
    return p, None


def own_refs(patient_ref):
    return {t: {f"{t}/{r['id']}" for r in mcp_server._search(t, patient_ref)} for t in ("Condition", "Encounter")}


def record_name(r):
    concept = r.get("code") or r.get("medicationCodeableConcept") or r.get("type")
    return name(concept[0] if isinstance(concept, list) else concept) or r["resourceType"]  # Encounter.type is a list


def add_record(request, body):
    p, err = writable_patient(request)
    if err:
        return err
    rtype, ref = body.get("type"), f"Patient/{p['id']}"
    if rtype not in records.PREFIX or rtype == "Patient":
        return error("That kind of record cannot be added.", 400)
    rid = f"{records.PREFIX[rtype]}-{secrets.token_hex(6)}"
    try:
        r = records.build(rtype, rid, ref, body.get("form") or {}, date.today(), own_refs(ref), active_services())
    except records.FormError as e:
        return error(str(e), 400)
    fhir_put(r)
    is_request = rtype == "ServiceRequest"
    log(request.state.user["username"], "create_request" if is_request else "add_record", rid if is_request else None,
        patient=ref, record=f"{rtype}/{rid}", name=record_name(r))
    return {"id": f"{rtype}/{rid}"}


def existing_record(request, patient):
    rtype, rid = request.path_params["rtype"], request.path_params["rid"]
    if rtype not in SEARCHABLE or not FHIR_ID.fullmatch(rid):
        return None
    r = mcp_server._read(f"{rtype}/{rid}")
    return r if r and mcp_server._owner(r) == f"Patient/{patient['id']}" else None


def edit_record(request, body):
    p, err = writable_patient(request)
    if err:
        return err
    old = existing_record(request, p)
    if old is None:
        return error("No such record for this patient.", 404)
    if (old["resourceType"] == "ServiceRequest" or not records.has_tag(old, records.TAG)
            or entered_in_error(old)):
        return error("Only records entered in this app can be edited. Remove it and add a new one instead.", 400)
    ref = f"Patient/{p['id']}"
    try:
        r = records.build(old["resourceType"], old["id"], ref, body.get("form") or {}, date.today(), own_refs(ref))
    except records.FormError as e:
        return error(str(e), 400)
    fhir_put(r)  # the FHIR server keeps the old version in the record's history
    log(request.state.user["username"], "edit_record", patient=ref, record=f"{r['resourceType']}/{r['id']}",
        name=record_name(r))
    return {"ok": True}


def remove_record(request, body):
    p, err = writable_patient(request)
    if err:
        return err
    old = existing_record(request, p)
    if old is None:
        return error("No such record for this patient.", 404)
    if entered_in_error(old):
        return error("This record is already removed.", 409)
    reason = str(body.get("reason") or "").strip()[:300]
    if not reason:
        return error("Say why this record is a mistake.", 400)
    fhir_put(records.mark_entered_in_error(old))
    is_request = old["resourceType"] == "ServiceRequest"
    log(request.state.user["username"], "remove_record", old["id"] if is_request else None, patient=f"Patient/{p['id']}",
        record=f"{old['resourceType']}/{old['id']}", name=record_name(old), reason=reason)
    return {"ok": True}


# ---------- packets ----------

def packet_id_or_none(request):
    pid = request.path_params["packet"]
    return pid if FHIR_ID.fullmatch(pid) else None


def list_packets(request):
    events = {}
    for e in query("SELECT * FROM audit WHERE case_id IS NOT NULL ORDER BY id"):
        events.setdefault(e["case_id"], []).append(e)
    new, tests, locked = [], [], locked_patients()
    case_ids = {evaluation.packet_of(c) for c in evaluation.all_cases()}
    for sr, p in all_requests():
        pid = sr["id"]
        draft = current_draft(pid)
        row = {"id": pid, "patient": patient_view(p, locked) if p else {"name": "?", "id": None},
               "service": name(sr.get("code")), "cpt": (sr.get("code", {}).get("coding") or [{}])[0].get("code"),
               "date": sr.get("authoredOn", "")[:10], "test_case": pid in case_ids,
               "draft_decision": (draft or {}).get("decision"), "draft_error": (draft or {}).get("error"),
               "citation_problems": sum(bool(a["problems"]) for a in ((draft or {}).get("answers") or {}).values()),
               "status": status_label(draft, review_state(events.get(pid, []), draft)), "queue": queue_state(pid)}
        (tests if row["test_case"] else new).append(row)
    new.sort(key=lambda r: (r["date"], r["id"]), reverse=True)
    return {"packets": new + sorted(tests, key=lambda r: r["id"])}


def get_packet(request):
    pid = packet_id_or_none(request)
    sr = mcp_server._read(f"ServiceRequest/{pid}") if pid else None
    current = mcp_server.request_policy(sr) if sr else None
    if current is None:
        return error("No such packet.", 404)
    for flag, action in (("opened", "open_packet"), ("print", "print_packet")):
        if request.query_params.get(flag):
            log(request.state.user["username"], action, pid)
    req = mcp_server.get_request(f"ServiceRequest/{pid}")
    draft = current_draft(pid)
    policy = (draft_policy(draft) if draft else None) or current
    events = packet_events(pid)
    review = review_state(events, draft)
    if draft and len(review["answers"]) == len(draft.get("answers") or {}) > 0:
        review["outcome"] = decide({c: a["status"] for c, a in review["answers"].items()}, policy["approve_if"])
    patient = mcp_server._read(req["patient"]) or {"id": req["patient"].split("/")[1]}
    case = test_case_of(pid)
    cited = [ref for a in ((draft or {}).get("answers") or {}).values() for ref in a["citations"]]
    labelled = [ref for e in (case or {}).get("expected", {}).values() for ref in e.get("citations", [])]
    return {
        "id": pid, "request": req, "patient": patient_view(patient), "policy": policy,
        "current_policy_version": current["version"], "test_case": case,
        "draft": draft, "review": review, "queue": queue_state(pid), "removed": entered_in_error(sr),
        "stale": staleness(draft, req["patient"]),
        "records": cited_records(cited + labelled, req["patient"], day(req["request_date"])),
        "audit": [e | {"detail": json.loads(e["detail"])} for e in reversed(events)]}


def cited_records(refs, patient_ref, request_day):
    """Each record cited by Claude or by the test-case labels, as the summary Claude saw (full text for notes).
    Records that do not exist, belong to someone else, or were entered in error are flagged instead of shown."""
    out, names = {}, mcp_server._condition_names(patient_ref) if refs else {}
    for ref in refs:
        if ref in out:
            continue
        r = mcp_server._read(ref) if mcp_server.REF.match(ref) else None
        if r is None:
            out[ref] = {"id": ref, "missing": "there is no such record"}
        elif mcp_server._owner(r) != patient_ref:
            out[ref] = {"id": ref, "missing": "it is not in this patient's records"}
        elif entered_in_error(r):
            out[ref] = {"id": ref, "missing": "it was removed from the chart (entered in error)"}
        else:
            out[ref] = summarize(r, request_day, names)
            if r["resourceType"] == "DocumentReference":
                out[ref].pop("preview", None)
                out[ref]["text"] = note_text(r)
    return out


def browse_records(request):
    pid = packet_id_or_none(request)
    if not pid:
        return error("No such packet.", 404)
    q = request.query_params
    return mcp_server.search_records(f"ServiceRequest/{pid}", q.get("type", ""), None, q.get("contains") or None)


def read_note(request):
    pid = packet_id_or_none(request)
    if not pid:
        return error("No such packet.", 404)
    return mcp_server.read_note(f"ServiceRequest/{pid}", request.query_params.get("id", ""))


def review_answer(request, body):
    pid = packet_id_or_none(request)
    draft = current_draft(pid) if pid else None
    if not draft or not draft.get("answers") or body.get("draft") != draft["id"]:
        return error("This draft has changed. Reload the page.", 409)
    criterion, status, note = body.get("criterion"), body.get("status"), str(body.get("note") or "").strip()[:2000]
    if criterion not in draft["answers"] or status not in STATUSES:
        return error("unknown criterion or status", 400)
    if review_state(packet_events(pid), draft)["decision"]:
        return error("This packet is already decided.", 409)
    if status != draft["answers"][criterion]["status"] and not note:
        return error("Say why you changed Claude's answer.", 400)
    log(request.state.user["username"], "review_answer", pid, draft=draft["id"], criterion=criterion, status=status,
        claude_status=draft["answers"][criterion]["status"], note=note)
    return {"ok": True}


def decide_packet(request, body):
    pid = packet_id_or_none(request)
    draft = current_draft(pid) if pid else None
    if not draft or body.get("draft") != draft["id"]:
        return error("This draft has changed. Reload the page.", 409)
    action, note = body.get("action"), str(body.get("note") or "").strip()[:2000]
    if action not in ("approve_packet", "send_back_packet"):
        return error("unknown action", 400)
    review = review_state(packet_events(pid), draft)
    if review["decision"]:
        return error("This packet is already decided.", 409)
    if set(review["answers"]) != set(draft.get("answers") or {}) or not review["answers"]:
        return error("Review every answer first.", 400)
    if action == "send_back_packet" and not note:
        return error("Say what is missing.", 400)
    patient_ref, username = packet_patient(pid), request.state.user["username"]
    if action == "approve_packet" and (why := staleness(draft, patient_ref)):
        return error(f"{why} Ask Claude to redraft before approving.", 409)
    self_entered = bool(query(
        "SELECT 1 FROM audit WHERE username = ? AND action IN (%s) AND json_extract(detail, '$.patient') = ? LIMIT 1"
        % ",".join("?" * len(CHART_ACTIONS)), (username, *CHART_ACTIONS, patient_ref)))
    log(username, action, pid, draft=draft["id"], note=note, self_entered=self_entered,
        outcome=decide({c: a["status"] for c, a in review["answers"].items()}, draft_policy(draft)["approve_if"]))
    return {"ok": True}


def run_agent(request, body):
    pid = packet_id_or_none(request)
    sr = mcp_server._read(f"ServiceRequest/{pid}") if pid else None
    if sr is None or not mcp_server.request_policy(sr) or entered_in_error(sr):
        return error("No such packet.", 404)
    if not enqueue(pid, request.state.user["username"]):
        return error("This packet is already waiting for Claude or being drafted.", 409)
    return {"queue": queue_state(pid)}


# ---------- test cases and evaluation runs ----------

TEST_LOCK = threading.Lock()


def label_test_case(request, body):
    """Mark a packet as a test case with the correct answer to every criterion, or change its labels. Each cited
    record must be one of the patient's own, and the patient's chart is locked while the case exists."""
    pid = packet_id_or_none(request)
    sr = mcp_server._read(f"ServiceRequest/{pid}") if pid else None
    policy = mcp_server.request_policy(sr) if sr and not entered_in_error(sr) else None
    if policy is None:
        return error("No such packet.", 404)
    if any(evaluation.packet_of(c) == pid for c in evaluation.file_cases()):
        return error("This is a built-in test case. It cannot be changed in the app.", 400)
    summary = str(body.get("summary") or "").strip()[:300]
    if not summary:
        return error("Describe the case in one line.", 400)
    given = body.get("expected") if isinstance(body.get("expected"), dict) else {}
    expected = {}
    for c in policy["criteria"]:
        e = given.get(c["id"]) if isinstance(given.get(c["id"]), dict) else {}
        cites = e.get("citations") if isinstance(e.get("citations"), list) else []
        cites = list(dict.fromkeys(str(x).strip() for x in cites if str(x).strip()))[:20]
        if e.get("status") not in STATUSES:
            return error(f"{c['id']}: choose the correct answer.", 400)
        if problems := mcp_server.check_answer(f"ServiceRequest/{pid}", c["id"], e["status"], cites)["problems"]:
            return error(f"{c['id']}: {'; '.join(problems)}", 400)
        expected[c["id"]] = {"status": e["status"], "citations": cites}
    username = request.state.user["username"]
    case = {"id": pid, "request": f"ServiceRequest/{pid}", "patient": sr["subject"]["reference"], "summary": summary,
            "source": "app", "policy": {"cpt": policy["cpt"], "version": policy["version"]},
            "approve_if": policy["approve_if"], "expected": expected, "labeled_by": username, "labeled_at": now()}
    with TEST_LOCK:
        evaluation.save_app_cases([c for c in evaluation.app_cases() if c["id"] != pid] + [case])
    log(username, "label_test_case", pid, patient=case["patient"], summary=summary,
        labels={k: v["status"] for k, v in expected.items()})
    return {"ok": True}


def remove_test_case(request, body):
    pid = packet_id_or_none(request)
    with TEST_LOCK:
        cases = evaluation.app_cases()
        if not any(c["id"] == pid for c in cases):
            return error("This packet is not a test case made in the app.", 404)
        evaluation.save_app_cases([c for c in cases if c["id"] != pid])
    log(request.state.user["username"], "remove_test_case", pid)
    return {"ok": True}


EVAL_LOCK = threading.Lock()
EVAL: dict = {}  # the evaluation run in progress: run, total, done, by, which, stop


def eval_status():
    with EVAL_LOCK:
        if not EVAL:
            return None
        return {k: EVAL[k] for k in ("run", "total", "done", "by", "which")} | {"stopping": EVAL["stop"].is_set()}


def start_eval(request, body):
    """Claude answers every chosen test case in a new run, two at a time, on the Claude plan; one run at a time."""
    load = {"all": evaluation.all_cases, "app": evaluation.app_cases, "file": evaluation.file_cases}.get(body.get("cases"))
    if not load:
        return error("Choose which test cases to run.", 400)
    cases, username = load(), request.state.user["username"]
    if not cases:
        return error("There are no test cases of that kind yet.", 400)
    name = f"eval-{datetime.now():%Y%m%d-%H%M%S}"
    with EVAL_LOCK:
        if EVAL:
            return error("An evaluation is already running.", 409)
        EVAL.update(run=name, total=len(cases), done=0, by=username, which=body["cases"], stop=threading.Event())
        log(username, "eval_started", run=name, which=body["cases"], cases=len(cases), model=agent.DEFAULT_MODEL)
        threading.Thread(target=_run_eval, args=(name, cases, username, EVAL["stop"]), daemon=True).start()
    return {"running": eval_status()}


def _run_eval(name, cases, username, stop):
    def progress(case, result):
        with EVAL_LOCK:
            EVAL["done"] += 1
    try:
        s = evaluation.run(name, cases, agent.DEFAULT_MODEL, stop=stop, progress=progress)
        log(username, "eval_finished", run=name, scored=s["cases_scored"], failed=len(s["failed"]), not_run=len(s["not_run"]),
            accuracy=s["answers"]["accuracy"], stopped=stop.is_set())
    except Exception as err:  # noqa: BLE001 - recorded, so people see why the run has no score
        log(username, "eval_finished", run=name, error=f"{type(err).__name__}: {err}")
    finally:
        with EVAL_LOCK:
            EVAL.clear()


def stop_eval(request, body):
    with EVAL_LOCK:
        if not EVAL:
            return error("No evaluation is running.", 409)
        EVAL["stop"].set()
        run = EVAL["run"]
    log(request.state.user["username"], "eval_stopped", run=run)
    return {"ok": True}


def eval_runs(request):
    runs = sorted(agent.RUNS.glob("*/score.json"), key=lambda p: p.stat().st_mtime, reverse=True)
    active = {cpt: policies.active(cpt) for cpt in policies.services()}
    cases = [c | {"service": (active.get(c["policy"]["cpt"]) or {}).get("service"),
                  "policy_changed": (active.get(c["policy"]["cpt"]) or {}).get("version") != c["policy"]["version"]}
             for c in evaluation.all_cases()]
    return {"runs": [json.loads(p.read_text(encoding="utf-8")) | {"saved": datetime.fromtimestamp(
        p.stat().st_mtime, timezone.utc).isoformat(timespec="seconds")} for p in runs],
            "running": eval_status(), "cases": cases}


# ---------- coverage policies ----------

def policy_meta(v):
    return {k: v.get(k) for k in ("version", "status", "authors", "created_at", "edited_at", "approved_by",
                                  "approved_at", "discarded_by", "discarded_at")}


def list_policies(request):
    out = []
    for cpt, vs in policies.services().items():
        if not vs:
            continue
        active = next((v for v in reversed(vs) if v["status"] == "approved"), None)
        out.append({"cpt": cpt, "service": (active or vs[-1])["policy"]["service"],
                    "active": active["version"] if active else None, "latest": vs[-1]["version"],
                    "draft": next((v["version"] for v in vs if v["status"] == "draft"), None),
                    "versions": [policy_meta(v) for v in vs]})
    return {"policies": out}


def get_policy_version(request):
    cpt, version = request.path_params["cpt"], request.path_params["version"]
    v = policies.get(cpt, version)
    if v is None:
        return error("No such policy version.", 404)
    vs = policies.versions(cpt)
    return v | {"cpt": cpt, "latest": vs[-1]["version"], "versions": [policy_meta(x) for x in vs],
                "active": next((x["version"] for x in reversed(vs) if x["status"] == "approved"), None)}


def save_policy(request, body):
    base, username = body.get("base_version"), request.state.user["username"]
    v = policies.save_draft(body.get("policy"), username, base if isinstance(base, int) else None)
    cpt = v["policy"]["cpt"]
    log(username, "save_policy_draft", cpt=cpt, version=v["version"], service=v["policy"]["service"])
    return {"cpt": cpt, "version": v["version"]}


def approve_policy(request, body):
    cpt, version, username = request.path_params["cpt"], request.path_params["version"], request.state.user["username"]
    v = policies.approve(cpt, version, username)  # refused when the approver wrote or edited the draft
    log(username, "approve_policy", cpt=cpt, version=version, service=v["policy"]["service"])
    return {"ok": True}


def discard_policy(request, body):
    cpt, version, username = request.path_params["cpt"], request.path_params["version"], request.state.user["username"]
    v = policies.discard(cpt, version, username)
    log(username, "discard_policy", cpt=cpt, version=version, service=v["policy"]["service"])
    return {"ok": True}


def _flat(text):
    """Text compared loosely: case, spacing, curly quotes and dashes ignored."""
    table = str.maketrans({"\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"', "\u2013": "-", "\u2014": "-"})
    return " ".join(str(text).translate(table).split()).casefold()


def policy_from_text(request, body):
    """Claude turns pasted policy text into a draft checklist, which is returned for the editor and not saved.
    Each criterion must quote the sentence it rests on; the quote is checked word for word against the text."""
    text = str(body.get("text") or "").strip()
    if len(text) < 200:
        return error("Paste the policy text: at least a paragraph.", 400)
    if len(text) > 60000:
        return error("The text is too long (at most 60,000 characters). Paste the section for one service.", 400)
    source = {"name": str(body.get("source_name") or "").strip()[:300], "url": str(body.get("source_url") or "").strip()[:500]}
    try:
        draft = agent.draft_policy(text)
    except agent.AgentError as err:
        return error(f"Claude could not draft the rules: {err}", 502)
    flat = _flat(text)
    quotes = {str(c.get("id")): bool(_flat(c.get("source_quote") or "")) and _flat(c.get("source_quote")) in flat
              for c in (draft.get("criteria") if isinstance(draft.get("criteria"), list) else []) if isinstance(c, dict)}
    draft["sources"] = [source]
    log(request.state.user["username"], "policy_from_text", chars=len(text), source=source["name"],
        criteria=len(quotes), quotes_found=sum(quotes.values()))
    return {"policy": draft, "quotes": quotes}


# ---------- backups ----------

def auto_backup(stop):
    """While the app runs: a backup whenever the newest is a day old, checked every hour."""
    while not stop.is_set():
        if (age := backup.age()) is None or age > backup.DAY:
            try:
                b = backup.make(DATABASE_URL or DB, "automatic")
                log(None, "backup_made", file=b["file"], records=b["total_records"], by="automatic")
            except Exception as err:  # noqa: BLE001  a failed backup must not stop the app; admins see it logged
                log(None, "backup_failed", error=str(err)[:300])
        stop.wait(3600)


def list_backups(request):
    failed = query("SELECT at, detail FROM audit WHERE action = 'backup_failed' ORDER BY id DESC LIMIT 1")
    return {"backups": backup.backups(), "folder": str(backup.DIR), "keep": backup.KEEP,
            "last_failure": failed[0] | {"error": json.loads(failed[0]["detail"])["error"]} if failed else None}


def make_backup(request, body):
    try:
        b = backup.make(DATABASE_URL or DB, request.state.user["username"])
    except backup.BackupError as err:
        return error(str(err), 409)
    log(request.state.user["username"], "backup_made", file=b["file"], records=b["total_records"])
    return b


def audit_log(request):
    rows = query("SELECT * FROM audit ORDER BY id DESC LIMIT 1000")
    packets, patients = {}, {}
    try:  # names for the page; the log itself keeps only IDs
        patients = {f"Patient/{p['id']}": patient_view(p, set())["name"]
                    for p in fhir_search("Patient?" + urllib.parse.urlencode({"_elements": "name", "_count": 500}))}
        packets = {sr["id"]: {"patient": patients.get(sr.get("subject", {}).get("reference")), "service": name(sr.get("code"))}
                   for sr, _ in all_requests()}
    except (mcp_server.ToolError, urllib.error.HTTPError):
        pass  # the FHIR server is down: the log still shows, without names
    return {"events": [e | {"detail": json.loads(e["detail"])} for e in rows], "packets": packets, "patients": patients}


async def tool_error(request, exc):
    if "cannot reach" in str(exc):
        return error("The patient record server is not answering. Try again in a minute; if it keeps happening, "
                     "tell whoever runs PA-Packet.", 502)
    return error(str(exc), 400)


async def policy_error(request, exc):
    return error(str(exc), 409 if isinstance(exc, policies.PolicyConflict) else 400)


ERROR_PAGE = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title} · PA-Packet</title><link rel="stylesheet" href="/static/style.css"></head>
<body><main class="error-page"><div class="error-card">
<a class="brand" href="/"><svg class="brand-mark" viewBox="0 0 32 32" aria-hidden="true" focusable="false"><rect width="32" height="32" rx="8" fill="#0e7490"/><path d="M12 8h6l5 5v10a1 1 0 0 1-1 1H12a1 1 0 0 1-1-1V9a1 1 0 0 1 1-1z" fill="none" stroke="#fff" stroke-width="2" stroke-linejoin="round"/><path d="m14 17 2 2 4-4" fill="none" stroke="#fff" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>PA-Packet</a>
<span class="tile"><svg class="icon lg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="10"/><path d="M12 8v4M12 16h.01"/></svg></span>
<h1>{title}</h1><p>{text}</p>
<div class="toolbar"><a class="btn primary" href="/app">Go to the app</a><a class="btn" href="/">Home page</a></div>
</div></main></body></html>"""


def error_page(request, status, title, text):
    """JSON for the API, a page for a browser. Only fixed text: nothing from the request is shown."""
    if request.url.path.startswith("/api/"):
        return error(text, status)
    return HTMLResponse(ERROR_PAGE.format(title=title, text=text), status)


async def http_error(request, exc):
    if exc.status_code == 404:
        return error_page(request, 404, "Page not found", "There is no page at this address. Check the link.")
    return error_page(request, exc.status_code, "Request not allowed", "The server cannot answer this request.")


async def server_error(request, exc):
    return error_page(request, 500, "Something went wrong",
                      "The server hit an error it did not expect and wrote the details to its log. Try again; "
                      "if it happens again, tell an admin.")


@asynccontextmanager
async def lifespan(app):
    init_db()
    stop = threading.Event()
    threading.Thread(target=auto_backup, args=(stop,), daemon=True, name="auto-backup").start()
    yield
    stop.set()


app = Starlette(
    routes=[
        Route("/", page("index.html")), Route("/login", page("login.html")), Route("/app", page("app.html")),
        Mount("/static", StaticFiles(directory=WEB / "static")),
        api("/api/login", login, method="POST"), api("/api/logout", logout, method="POST"), api("/api/me", me),
        api("/api/account/password", change_password, method="POST"),
        api("/api/account/two-step", start_two_step, method="POST"),
        api("/api/account/two-step/confirm", confirm_two_step, method="POST"),
        api("/api/account/two-step/off", stop_two_step, method="POST"),
        api("/api/users", list_users, "manage_users"), api("/api/users", add_user, "manage_users", "POST"),
        api("/api/users/{username}", update_user, "manage_users", "POST"),
        api("/api/options", options),
        api("/api/patients", list_patients), api("/api/patients", create_patient, "edit_chart", "POST"),
        api("/api/patients/sample", load_sample_patient, "edit_chart", "POST"),
        api("/api/test-system/patients", search_test_system, "edit_chart"),
        api("/api/test-system/import", import_test_patient, "edit_chart", "POST"),
        api("/api/patients/{pid}", get_patient),
        api("/api/patients/{pid}/records", add_record, "edit_chart", "POST"),
        api("/api/patients/{pid}/records/{rtype}/{rid}", edit_record, "edit_chart", "POST"),
        api("/api/patients/{pid}/records/{rtype}/{rid}/remove", remove_record, "edit_chart", "POST"),
        api("/api/packets", list_packets), api("/api/packets/{packet}", get_packet),
        api("/api/packets/{packet}/records", browse_records), api("/api/packets/{packet}/note", read_note),
        api("/api/packets/{packet}/review", review_answer, "review", "POST"),
        api("/api/packets/{packet}/decision", decide_packet, "review", "POST"),
        api("/api/packets/{packet}/run", run_agent, "draft", "POST"),
        api("/api/packets/{packet}/test-case", label_test_case, "review", "POST"),
        api("/api/packets/{packet}/test-case/remove", remove_test_case, "review", "POST"),
        api("/api/policies", list_policies), api("/api/policies", save_policy, "edit_policy", "POST"),
        api("/api/policies/from-text", policy_from_text, "edit_policy", "POST"),
        api("/api/policies/{cpt}/{version:int}", get_policy_version),
        api("/api/policies/{cpt}/{version:int}/approve", approve_policy, "approve_policy", "POST"),
        api("/api/policies/{cpt}/{version:int}/discard", discard_policy, "edit_policy", "POST"),
        api("/api/eval", eval_runs), api("/api/eval/start", start_eval, "run_eval", "POST"),
        api("/api/eval/stop", stop_eval, "run_eval", "POST"), api("/api/audit", audit_log),
        api("/api/backups", list_backups, "backup"), api("/api/backups", make_backup, "backup", "POST"),
    ],
    middleware=[Middleware(Guard)],
    exception_handlers={mcp_server.ToolError: tool_error, policies.PolicyError: policy_error,
                        HTTPException: http_error, Exception: server_error},
    lifespan=lifespan,
)


def main():
    ap = argparse.ArgumentParser(description="PA-Packet app")
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--host", default="127.0.0.1", help="0.0.0.0 only inside a container (docker-compose.yml)")
    sub = ap.add_subparsers(dest="command")
    add = sub.add_parser("adduser", help="create an account or reset its password (also re-enables it and turns "
                                         "two-step sign-in off, for a lost phone)")
    add.add_argument("username")
    add.add_argument("--role", choices=ROLES, default="admin")
    args = ap.parse_args()
    init_db()
    if args.command == "adduser":
        username = args.username.lower()
        if not USERNAME.fullmatch(username):
            sys.exit("username: 2 to 32 of a-z, 0-9, _ . -")
        if sys.stdin.isatty():
            password = getpass.getpass("Password (10 or more characters): ")
            if getpass.getpass("Again: ") != password:
                sys.exit("passwords differ")
        else:
            password = sys.stdin.readline().rstrip("\r\n")
        if len(password) < 10:
            sys.exit("password must be at least 10 characters")
        salt = secrets.token_bytes(16)
        query("INSERT INTO users (username, salt, hash, role) VALUES (?, ?, ?, ?) ON CONFLICT(username) DO UPDATE SET "
              "salt = excluded.salt, hash = excluded.hash, role = excluded.role, must_change = 0, disabled = 0, "
              "totp_secret = NULL, totp_pending = NULL",
              (username, salt, password_hash(password, salt), args.role))
        query("DELETE FROM sessions WHERE username = ?", (username,))  # a reset signs the account out everywhere
        log(username, "account_saved", role=args.role)
        print(f"saved {username} ({args.role})")
    else:
        import uvicorn
        uvicorn.run(app, host=args.host, port=args.port)


if __name__ == "__main__":
    main()

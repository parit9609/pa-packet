"""The app's database: SQLite in output/app.db when the app runs on its own, Postgres (DATABASE_URL) in Docker.

    users, sessions, audit   accounts, sign-ins and the append-only audit log (web.py)
    policy_versions          every version of every coverage policy (policies.py)
    drafts                   every agent result: drafts asked for on a packet's page (run "app") and each
                             evaluation run's answers (agent.py)
    eval_runs                each evaluation run's score (evaluation.py)
    test_cases               test cases marked in the app; the 69 in eval/cases.json stay in the repo (evaluation.py)
    jobs                     the drafting queue: each packet Claude is asked to draft, its state, and how long, how
                             many tokens and what API-equivalent cost the run took (jobs.py)

A policy, a draft, a score and a test case's labels are kept whole as JSON text, as the audit log's detail is, so
the same SQL runs on both databases. Any process that queries first creates missing tables: the MCP server and the
scripts may run before the app ever has.
"""
import json
import os
import re
import sqlite3
import sys
import threading
import time
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "output" / "app.db"  # SQLite, when the app runs on its own (no DATABASE_URL)
DATABASE_URL = os.environ.get("DATABASE_URL")  # postgresql://... in Docker, or a hosted one such as Neon (README)

TABLES = """
CREATE TABLE IF NOT EXISTS policy_versions (cpt TEXT NOT NULL, version INTEGER NOT NULL, status TEXT NOT NULL,
    authors TEXT NOT NULL, created_at TEXT NOT NULL, edited_at TEXT, approved_by TEXT, approved_at TEXT,
    discarded_by TEXT, discarded_at TEXT, policy TEXT NOT NULL, PRIMARY KEY (cpt, version));
CREATE TABLE IF NOT EXISTS drafts (run TEXT NOT NULL, packet TEXT NOT NULL, id TEXT NOT NULL, model TEXT,
    decision TEXT, error_kind TEXT, saved_at TEXT NOT NULL, result TEXT NOT NULL, PRIMARY KEY (run, packet));
CREATE INDEX IF NOT EXISTS drafts_by_packet ON drafts (packet);
CREATE TABLE IF NOT EXISTS eval_runs (name TEXT PRIMARY KEY, model TEXT, saved_at TEXT NOT NULL, score TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS test_cases (id TEXT PRIMARY KEY, request TEXT NOT NULL, patient TEXT, summary TEXT,
    labeled_by TEXT, saved_at TEXT NOT NULL, data TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS jobs (id TEXT PRIMARY KEY, packet TEXT NOT NULL, username TEXT NOT NULL, model TEXT NOT NULL,
    state TEXT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0, queued_at TEXT NOT NULL, started_at TEXT,
    finished_at TEXT, lease_until DOUBLE PRECISION, error TEXT, usage TEXT);
CREATE UNIQUE INDEX IF NOT EXISTS jobs_one_open ON jobs (packet) WHERE state IN ('queued', 'running');
CREATE INDEX IF NOT EXISTS jobs_by_state ON jobs (state, queued_at);
"""
APP_TABLES = ("policy_versions", "drafts", "eval_runs", "test_cases")  # what the app kept as files in output/ before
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
""" + TABLES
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
""" + TABLES
_READY: set[str] = set()
_LOCK = threading.RLock()
_POOLS: dict[str, Any] = {}


def _pool():
    """This process's open connections to DATABASE_URL, reused: a new one to a hosted database costs a TLS handshake.
    One idle for a while is checked before use, since a hosted database such as Neon closes them when it sleeps."""
    if DATABASE_URL not in _POOLS:
        with _LOCK:
            if DATABASE_URL not in _POOLS:
                from psycopg.rows import dict_row  # only in the venv and the Docker image; SQLite needs nothing
                from psycopg_pool import ConnectionPool
                _POOLS[DATABASE_URL] = ConnectionPool(
                    DATABASE_URL, min_size=1, max_size=10, timeout=15, open=True, check=_check_if_idle,
                    kwargs={"row_factory": dict_row, "prepare_threshold": None})  # None: also through a PgBouncer pooler
    return _POOLS[DATABASE_URL]


def _check_if_idle(con):
    # a check is a round trip (over 100 ms to a hosted database): skip it for a connection used in the last 30 s
    from psycopg_pool import ConnectionPool
    if time.monotonic() - getattr(con, "pa_used", 0) > 30:
        ConnectionPool.check_connection(con)
    con.pa_used = time.monotonic()


def _run(sql, params=()):
    if DATABASE_URL:
        sql = re.sub(r"json_extract\((\w+), '\$\.(\w+)'\)", r"(\1::json ->> '\2')", sql.replace("?", "%s"))
        with _pool().connection() as con:  # commits when the block ends, rolls back on an error
            cur = con.execute(sql, params or None)  # None: a script of several statements is allowed
            return cur.fetchall() if cur.description else []
    with closing(sqlite3.connect(DB, timeout=10)) as con, con:
        con.row_factory = sqlite3.Row
        return [dict(r) for r in con.execute(sql, params)]


def query(sql, params=()):
    """Rows as dicts. The SQL is written for SQLite; for Postgres its ? placeholders and json_extract(col, '$.key')
    become %s and (col::json ->> 'key') here."""
    if (DATABASE_URL or str(DB)) not in _READY:
        with _LOCK:
            if (DATABASE_URL or str(DB)) not in _READY:
                if not DATABASE_URL:
                    DB.parent.mkdir(parents=True, exist_ok=True)
                found = _run("SELECT to_regclass('jobs') AS t" if DATABASE_URL else
                             "SELECT name AS t FROM sqlite_master WHERE name = 'jobs'")
                if not found or found[0]["t"] is None:  # the newest table: no need to touch a database that has it
                    init_db()
                _READY.add(DATABASE_URL or str(DB))
    return _run(sql, params)


def init_db():
    """Create every table that is missing; the app runs this when it starts."""
    with _LOCK:
        if DATABASE_URL:  # a new Postgres database gets every column at once; the steps below are SQLite's history
            _run(PG_SCHEMA)
        else:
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
                                  ("totp_secret", "TEXT"), ("totp_pending", "TEXT"),
                                  ("totp_last", "INTEGER NOT NULL DEFAULT 0"), ("totp_required", "INTEGER NOT NULL DEFAULT 0")):
                    if col not in cols:  # two-step sign-in: the app's secret, one being set up, the last code used, required
                        con.execute(f"ALTER TABLE users ADD COLUMN {col} {kind}")
                if "last_seen" not in {r[1] for r in con.execute("PRAGMA table_info(sessions)")}:  # older sessions: sign in again
                    con.execute("ALTER TABLE sessions ADD COLUMN last_seen REAL NOT NULL DEFAULT 0")
        _READY.add(DATABASE_URL or str(DB))


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def stamp(ts=None):
    """A UTC time to the microsecond, for ordering rows saved within the same second."""
    return datetime.fromtimestamp(time.time() if ts is None else ts, timezone.utc).isoformat(timespec="microseconds")


def log(username, action, case_id=None, **detail):
    query("INSERT INTO audit (at, username, action, case_id, detail) VALUES (?, ?, ?, ?, ?)",
          (now(), username, action, case_id, json.dumps(detail)))

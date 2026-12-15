"""The database a test uses: a new SQLite file, or with PA_TEST_DATABASE_URL set, an emptied Postgres database.

    docker compose exec db createdb -U pa_packet pa_packet_test     # once
    docker compose run --rm -e PA_TEST_DATABASE_URL=postgresql://pa_packet:PASSWORD@db/pa_packet_test \
        app python -m unittest discover -s tests

The tests empty that database, so it must not be the app's own (DATABASE_URL)."""
import os
import tempfile
from pathlib import Path
from unittest import mock

from pa_packet import db, policies

PG = os.environ.get("PA_TEST_DATABASE_URL")
# A test that forgets use() still never touches the app's own database.
db.DB, db.DATABASE_URL = Path(tempfile.mkdtemp()) / "app.db", None


def use(test, path):
    """Point the app at an empty database for one test: path (SQLite) or PA_TEST_DATABASE_URL."""
    if PG and PG == os.environ.get("DATABASE_URL"):
        raise RuntimeError("PA_TEST_DATABASE_URL is the app's own database; the tests would empty it")
    for p in (mock.patch.object(db, "DB", path), mock.patch.object(db, "DATABASE_URL", PG),
              mock.patch.object(policies, "_SEEDED", set())):  # the shipped policies go into each new database
        p.start()
        test.addCleanup(p.stop)
    if PG:
        db.query("DROP TABLE IF EXISTS users, sessions, audit, alembic_version, jobs, " + ", ".join(db.APP_TABLES))
    db.init_db()


def errors():
    """What a refused write raises, on either database."""
    import sqlite3

    import psycopg
    return (sqlite3.DatabaseError, psycopg.Error)

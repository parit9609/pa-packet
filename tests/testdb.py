"""The database a test uses: a new SQLite file, or with PA_TEST_DATABASE_URL set, an emptied Postgres database.

    docker compose exec db createdb -U pa_packet pa_packet_test     # once
    docker compose run --rm -e PA_TEST_DATABASE_URL=postgresql://pa_packet:PASSWORD@db/pa_packet_test \
        app python -m unittest discover -s tests

The tests empty that database, so it must not be the app's own (DATABASE_URL)."""
import os
from unittest import mock

PG = os.environ.get("PA_TEST_DATABASE_URL")


def use(test, web, path):
    """Point web at an empty database for one test: path (SQLite) or PA_TEST_DATABASE_URL."""
    if PG and PG == os.environ.get("DATABASE_URL"):
        raise RuntimeError("PA_TEST_DATABASE_URL is the app's own database; the tests would empty it")
    for p in (mock.patch.object(web, "DB", path), mock.patch.object(web, "DATABASE_URL", PG)):
        p.start()
        test.addCleanup(p.stop)
    if PG:
        web.query("DROP TABLE IF EXISTS users, sessions, audit")
    web.init_db()

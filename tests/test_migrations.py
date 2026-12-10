"""The Alembic migrations in migrations/versions/, run on a test database: 0001 is safe on a database the app has
already made its tables in, and on one without them it makes tables the app works with. Needs the venv."""
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

import testdb

from pa_packet import agent, db, evaluation, policies

ROOT = Path(__file__).resolve().parent.parent
READY = importlib.util.find_spec("alembic")


@unittest.skipUnless(READY, "needs the venv")
class MigrationTests(unittest.TestCase):
    def setUp(self):
        from alembic.config import Config
        testdb.use(self, Path(tempfile.mkdtemp()) / "app.db")  # the app has made every table, as on a running setup
        self.cfg = Config()
        self.cfg.set_main_option("script_location", str(ROOT / "migrations"))

    def alembic(self, action, target):
        from alembic import command
        getattr(command, action)(self.cfg, target)

    def tables(self):
        return {r["t"] for r in db.query(
            "SELECT table_name AS t FROM information_schema.tables WHERE table_schema = 'public'" if db.DATABASE_URL
            else "SELECT name AS t FROM sqlite_master WHERE type = 'table'")}

    def test_0001_on_a_database_that_already_has_the_tables(self):
        self.alembic("upgrade", "head")
        self.assertEqual(db.query("SELECT version_num FROM alembic_version"), [{"version_num": "0001"}])

    def test_0001_makes_the_tables_the_app_uses_and_downgrade_drops_them(self):
        self.alembic("upgrade", "head")
        self.alembic("downgrade", "base")
        self.assertFalse(set(db.APP_TABLES) & self.tables())
        self.assertIn("users", self.tables())  # older than Alembic: left alone
        self.alembic("upgrade", "head")
        self.assertLessEqual(set(db.APP_TABLES), self.tables())
        self.assertEqual(sorted(policies.services()), ["72148", "73721"])  # the shipped policies go in as version 1
        agent.save("app", "r-1", json.dumps({"decision": "meets_criteria"}))
        self.assertEqual(agent.saved("app", "r-1"), {"decision": "meets_criteria"})
        evaluation.save_app_case({"id": "r-1", "request": "ServiceRequest/r-1", "summary": "x"})
        evaluation.save_score("eval-1", {"run": "eval-1", "model": "sonnet"})
        self.assertEqual(([c["id"] for c in evaluation.app_cases()], [r["run"] for r in evaluation.runs()]),
                         (["r-1"], ["eval-1"]))


if __name__ == "__main__":
    unittest.main()

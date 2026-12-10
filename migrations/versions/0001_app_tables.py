"""Add policy_versions, drafts, eval_runs and test_cases

The four tables that replaced the files in output/: policy versions, agent drafts, evaluation scores and the test
cases marked in the app. users, sessions and audit came before Alembic; pa_packet/db.py makes them.

IF NOT EXISTS: a database the app has already started on has these tables (db.py makes missing ones), and this
revision then only records that it is at 0001. The SQL is copied here, not imported from db.py, so this revision
stays what it was when db.py changes.

Revision ID: 0001
Revises:
Create Date: 2026-12-10
"""
from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0001"
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABLES = (
    """CREATE TABLE IF NOT EXISTS policy_versions (cpt TEXT NOT NULL, version INTEGER NOT NULL, status TEXT NOT NULL,
        authors TEXT NOT NULL, created_at TEXT NOT NULL, edited_at TEXT, approved_by TEXT, approved_at TEXT,
        discarded_by TEXT, discarded_at TEXT, policy TEXT NOT NULL, PRIMARY KEY (cpt, version))""",
    """CREATE TABLE IF NOT EXISTS drafts (run TEXT NOT NULL, packet TEXT NOT NULL, id TEXT NOT NULL, model TEXT,
        decision TEXT, error_kind TEXT, saved_at TEXT NOT NULL, result TEXT NOT NULL, PRIMARY KEY (run, packet))""",
    "CREATE INDEX IF NOT EXISTS drafts_by_packet ON drafts (packet)",
    """CREATE TABLE IF NOT EXISTS eval_runs (name TEXT PRIMARY KEY, model TEXT, saved_at TEXT NOT NULL,
        score TEXT NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS test_cases (id TEXT PRIMARY KEY, request TEXT NOT NULL, patient TEXT, summary TEXT,
        labeled_by TEXT, saved_at TEXT NOT NULL, data TEXT NOT NULL)""",
)


def upgrade() -> None:
    for sql in TABLES:
        op.execute(sql)


def downgrade() -> None:
    # Deletes every policy version, draft, score and app test case in them: make a backup first.
    for table in ("test_cases", "eval_runs", "drafts", "policy_versions"):
        op.execute(f"DROP TABLE IF EXISTS {table}")

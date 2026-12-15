"""Add jobs: the drafting queue

Each packet Claude is asked to draft is a row: queued, running (a worker holds it until lease_until), done or failed,
with how long it waited and ran, and the tokens and API-equivalent cost the run took. Kept in the database so a
restart loses no request and any app process can see the queue. pa_packet/jobs.py reads and writes it.

IF NOT EXISTS, as 0001: the app makes missing tables when it starts. The SQL is copied from db.py.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-15
"""
from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0002"
down_revision: Union[str, Sequence[str], None] = "0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABLES = (
    """CREATE TABLE IF NOT EXISTS jobs (id TEXT PRIMARY KEY, packet TEXT NOT NULL, username TEXT NOT NULL,
        model TEXT NOT NULL, state TEXT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0, queued_at TEXT NOT NULL,
        started_at TEXT, finished_at TEXT, lease_until DOUBLE PRECISION, error TEXT, usage TEXT)""",
    "CREATE UNIQUE INDEX IF NOT EXISTS jobs_one_open ON jobs (packet) WHERE state IN ('queued', 'running')",
    "CREATE INDEX IF NOT EXISTS jobs_by_state ON jobs (state, queued_at)",
)


def upgrade() -> None:
    for sql in TABLES:
        op.execute(sql)


def downgrade() -> None:
    # Loses the queue and the drafting history in it; the drafts themselves are in the drafts table.
    op.execute("DROP TABLE IF EXISTS jobs")

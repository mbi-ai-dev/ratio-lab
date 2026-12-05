"""orders.modes, jobs.mode, runs.mode (protocol v2)

Revision ID: 0019
Revises: 0018
Create Date: 2026-12-05 16:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0019"
down_revision: str | None = "0018"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # plain ADD COLUMN keeps the append-only triggers of runs
    op.add_column("orders", sa.Column("modes", sa.JSON(), nullable=False, server_default="[]"))
    op.add_column("jobs", sa.Column("mode", sa.String(16), nullable=True))
    op.add_column("runs", sa.Column("mode", sa.String(16), nullable=True))


def downgrade() -> None:
    op.execute("ALTER TABLE runs DROP COLUMN mode")
    op.execute("ALTER TABLE jobs DROP COLUMN mode")
    op.execute("ALTER TABLE orders DROP COLUMN modes")

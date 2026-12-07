"""case_parses: neutralised spoiler phrases

Revision ID: 0017
Revises: 0016
Create Date: 2026-12-05 14:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0017"
down_revision: str | None = "0016"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # plain ADD COLUMN keeps the append-only triggers of case_parses
    op.add_column(
        "case_parses", sa.Column("neutralised", sa.JSON(), nullable=False, server_default="[]")
    )


def downgrade() -> None:
    op.execute("ALTER TABLE case_parses DROP COLUMN neutralised")

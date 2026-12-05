"""judge_scores.scores: the five dimensions of protocol v2

Revision ID: 0020
Revises: 0019
Create Date: 2026-12-06 10:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0020"
down_revision: str | None = "0019"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # plain ADD COLUMN keeps the append-only trigger of judge_scores
    op.add_column("judge_scores", sa.Column("scores", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.execute("ALTER TABLE judge_scores DROP COLUMN scores")

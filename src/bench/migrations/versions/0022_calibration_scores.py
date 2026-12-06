"""calibration_ratings.scores: the five dimensions of protocol v2

Revision ID: 0022
Revises: 0021
Create Date: 2026-12-06 14:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0022"
down_revision: str | None = "0021"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # plain ADD COLUMN keeps the append-only trigger of calibration_ratings
    op.add_column("calibration_ratings", sa.Column("scores", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.execute("ALTER TABLE calibration_ratings DROP COLUMN scores")

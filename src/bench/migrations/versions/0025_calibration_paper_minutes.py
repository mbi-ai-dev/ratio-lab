"""calibration_ratings.paper_minutes: the time written on a paper sheet

Revision ID: 0025
Revises: 0024
Create Date: 2026-12-10 12:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0025"
down_revision: str | None = "0024"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # plain ADD COLUMN keeps the append-only trigger of calibration_ratings
    op.add_column("calibration_ratings", sa.Column("paper_minutes", sa.Integer(), nullable=True))


def downgrade() -> None:
    op.execute("ALTER TABLE calibration_ratings DROP COLUMN paper_minutes")

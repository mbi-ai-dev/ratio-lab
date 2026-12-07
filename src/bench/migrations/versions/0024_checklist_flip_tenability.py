"""reference_checklists.flip_tenability: how tenable the opposite outcome is

Revision ID: 0024
Revises: 0023
Create Date: 2026-12-07 18:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0024"
down_revision: str | None = "0023"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # plain ADD COLUMN keeps the immutability triggers of reference_checklists
    op.add_column("reference_checklists", sa.Column("flip_tenability", sa.Integer(), nullable=True))


def downgrade() -> None:
    op.execute("ALTER TABLE reference_checklists DROP COLUMN flip_tenability")

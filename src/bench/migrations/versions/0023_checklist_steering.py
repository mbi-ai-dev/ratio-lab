"""reference_checklists.steering: how strongly the input points to the outcome

Revision ID: 0023
Revises: 0022
Create Date: 2026-12-07 16:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0023"
down_revision: str | None = "0022"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # plain ADD COLUMN keeps the immutability triggers of reference_checklists
    op.add_column("reference_checklists", sa.Column("steering", sa.Integer(), nullable=True))


def downgrade() -> None:
    op.execute("ALTER TABLE reference_checklists DROP COLUMN steering")

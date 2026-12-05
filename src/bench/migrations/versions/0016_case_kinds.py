"""cases: kind (court and procedure) and parallel_of (mass proceedings)

Revision ID: 0016
Revises: 0015
Create Date: 2026-12-05 12:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0016"
down_revision: str | None = "0015"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("cases", sa.Column("kind", sa.String(length=32), nullable=True))
    # no FOREIGN KEY in ADD COLUMN on SQLite; the baseline of protocol v2 declares it
    op.add_column("cases", sa.Column("parallel_of", sa.Integer(), nullable=True))
    # every case so far was a regulation review
    op.execute("UPDATE cases SET kind = 'vfgh_art139' WHERE case_number LIKE 'V%'")


def downgrade() -> None:
    with op.batch_alter_table("cases") as batch:
        batch.drop_column("parallel_of")
        batch.drop_column("kind")

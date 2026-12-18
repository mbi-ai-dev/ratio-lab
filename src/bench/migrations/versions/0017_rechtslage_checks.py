"""rechtslage checks: can the RIS lookup fetch the norms the court quotes (bench.rechtslage)

Revision ID: 0017
Revises: 0016
Create Date: 2026-12-18 23:48:10.564256
"""

from collections.abc import Sequence

import sqlalchemy as sa
import sqlmodel.sql.sqltypes
from alembic import op

revision: str = "0017"
down_revision: str | None = "0016"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "rechtslage_checks",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("case_id", sa.Integer(), nullable=False),
        sa.Column("parse_id", sa.Integer(), nullable=True),
        sa.Column("stichtag", sa.Date(), nullable=False),
        sa.Column("items", sa.JSON(), nullable=False),
        sa.Column("regulations", sa.JSON(), nullable=False),
        sa.Column("retrievable", sa.Boolean(), nullable=False),
        sa.Column("checked_at", sqlmodel.sql.sqltypes.UTCDateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ["case_id"],
            ["cases.id"],
        ),
        sa.ForeignKeyConstraint(
            ["parse_id"],
            ["case_parses.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    with op.batch_alter_table("rechtslage_checks", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_rechtslage_checks_case_id"), ["case_id"], unique=False)


def downgrade() -> None:
    with op.batch_alter_table("rechtslage_checks", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_rechtslage_checks_case_id"))

    op.drop_table("rechtslage_checks")

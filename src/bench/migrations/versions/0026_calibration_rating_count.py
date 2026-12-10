"""calibration_ratings: no more ratings per item than planned (one, two if double)

Revision ID: 0026
Revises: 0025
Create Date: 2026-12-10 18:00:00
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0026"
down_revision: str | None = "0025"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # the check in calibration.rate runs before the insert; two submits that overlap both
    # pass it, so the database refuses the rating that is one too many
    if op.get_bind().dialect.name == "sqlite":
        op.execute(
            "CREATE TRIGGER calibration_ratings_enough BEFORE INSERT ON calibration_ratings "
            "WHEN (SELECT COUNT(*) FROM calibration_ratings WHERE item_id = NEW.item_id) >= "
            "(SELECT CASE WHEN double THEN 2 ELSE 1 END FROM calibration_items "
            "WHERE id = NEW.item_id) "
            "BEGIN SELECT RAISE(ABORT, 'calibration item already rated'); END"
        )


def downgrade() -> None:
    if op.get_bind().dialect.name == "sqlite":
        op.execute("DROP TRIGGER calibration_ratings_enough")

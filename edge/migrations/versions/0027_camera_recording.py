"""anpr_cameras.recording: the tablet's Rekaman switch per plate camera

Revision ID: 0027
Revises: 0026
Create Date: 2026-12-22 09:00:00

The continuous recording (spbe-rekam, spbe_edge/recording.py) records every enabled camera whose
recording is true; switched off, its ffmpeg stops within one check. The plate read ignores it.
Every camera starts on, as before this column. Not a contract table: no outbox trigger. Downgrade
drops the column.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0027"
down_revision: str | Sequence[str] | None = "0026"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "anpr_cameras",
        sa.Column("recording", sa.Boolean(), server_default=sa.true(), nullable=False),
    )


def downgrade() -> None:
    op.drop_column("anpr_cameras", "recording")

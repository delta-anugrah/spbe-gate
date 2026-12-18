"""gate voice speed: audio_output.speed, the tablet's playback speed in percent (85 by default)

Revision ID: 0023
Revises: 0022
Create Date: 2026-12-18 12:00:00

The tablet plays the gate's voice clips at speed / 100 (Setelan Gate "Kecepatan suara"; Abel
2026-12-18: the clips sounded too fast). 75, 85 or 100; a row already saved takes 85 like a new one.
The gate speaker (aplay) cannot change speed and stays at 100. Downgrade drops the column. Not a
contract table: no outbox trigger.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0023"
down_revision: str | Sequence[str] | None = "0022"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "audio_output",
        sa.Column("speed", sa.SmallInteger(), server_default=sa.text("85"), nullable=False),
    )
    op.create_check_constraint(
        op.f("ck_audio_output_speed"), "audio_output", "speed IN (75, 85, 100)"
    )


def downgrade() -> None:
    op.drop_column("audio_output", "speed")

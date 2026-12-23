"""lane_modes: a lane's gate mode, Otomatis (AUTO) or Manual (MANUAL), set on the Gate page

Revision ID: 0036
Revises: 0035
Create Date: 2026-12-23 12:00:00

The RFID readers pick up tags of trucks merely passing by and start a pass (Abel 2026-12-23). On a
MANUAL lane a tag or the loop starts a pass only in the 15-second window the gate keeper's
"Mulai scan" opens; a pass already running is never affected. No row: AUTO, so a site changes
nothing. The edge validates and writes it (api/lanes.py). Not a contract table: no outbox trigger.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0036"
down_revision: str | Sequence[str] | None = "0035"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "lane_modes",
        sa.Column("lane_id", sa.Text(), nullable=False),
        sa.Column("mode", sa.Text(), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("updated_by", sa.Uuid(), nullable=True),
        sa.CheckConstraint("mode IN ('AUTO', 'MANUAL')", name=op.f("ck_lane_modes_mode")),
        sa.PrimaryKeyConstraint("lane_id", name=op.f("pk_lane_modes")),
    )


def downgrade() -> None:
    op.drop_table("lane_modes")

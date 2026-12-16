"""barrier_rules: which barriers of a two-barrier lane open for each vehicle type

Revision ID: 0014
Revises: 0013
Create Date: 2026-12-16 12:00:00

A gate lane may have two barriers side by side (left, right relays). A Developer sets per vehicle
type which of them opens; a missing row reads as 'both'. No seed rows. Not a contract table: no
outbox trigger.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0014"
down_revision: str | Sequence[str] | None = "0013"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "barrier_rules",
        sa.Column("vehicle_type", sa.Text(), nullable=False),
        sa.Column("barriers", sa.Text(), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("updated_by", sa.Uuid(), nullable=True),
        sa.CheckConstraint(
            "vehicle_type IN ('SKID_TANK', 'AGENT_TRUCK')",
            name=op.f("ck_barrier_rules_vehicle_type"),
        ),
        sa.CheckConstraint(
            "barriers IN ('both', 'left', 'right')", name=op.f("ck_barrier_rules_barriers")
        ),
        sa.PrimaryKeyConstraint("vehicle_type", name=op.f("pk_barrier_rules")),
    )


def downgrade() -> None:
    op.drop_table("barrier_rules")

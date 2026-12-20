"""barrier_relays: a lane's barrier relay numbers as set on the Perangkat page, tab Palang

Revision ID: 0025
Revises: 0024
Create Date: 2026-12-18 18:00:00

The relay numbers (raise per barrier, lower per barrier) came only from config.yaml's
lanes[].io, which needs SSH to change (Abel 2026-12-18: Vicki rewires the ESP32 board, 2 up 1,
3 down both, 4 up 2). A row overrides that lane's config.yaml numbers; no row: config.yaml. The
edge validates and writes it (api/barrier.py). Not a contract table: no outbox trigger.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0025"
down_revision: str | Sequence[str] | None = "0024"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "barrier_relays",
        sa.Column("lane_id", sa.Text(), nullable=False),
        sa.Column("barrier_coils", sa.ARRAY(sa.SmallInteger()), nullable=False),
        sa.Column("close_coils", sa.ARRAY(sa.SmallInteger()), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("updated_by", sa.Uuid(), nullable=True),
        sa.PrimaryKeyConstraint("lane_id", name=op.f("pk_barrier_relays")),
    )


def downgrade() -> None:
    op.drop_table("barrier_relays")

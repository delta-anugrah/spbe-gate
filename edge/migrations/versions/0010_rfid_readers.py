"""rfid_readers, rfid_antennas: the RFID readers, set on the web app's Reader RFID page (Developer)

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-15 09:00:00

They replace devices.rfid_readers and lanes[].rfid of the edge config (ADR 0003): the edge checks
these tables every few seconds and (re)connects the readers that changed. An antenna with no lane
is a registration desk: its reads show on the Tag RFID page and never reach a lane. Not a
contract table: no outbox trigger.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0010"
down_revision: str | Sequence[str] | None = "0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

NOW = sa.text("now()")


def upgrade() -> None:
    op.create_table(
        "rfid_readers",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("driver", sa.Text(), nullable=False),
        sa.Column("host", sa.Text(), nullable=False),
        sa.Column("port", sa.Integer(), nullable=False),
        sa.Column("enabled", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_by", sa.Uuid(), nullable=True),
        sa.CheckConstraint("driver IN ('uhf_tcp', 'sim')", name=op.f("ck_rfid_readers_driver")),
        sa.CheckConstraint("port BETWEEN 1 AND 65535", name=op.f("ck_rfid_readers_port")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_rfid_readers")),
    )
    # a deleted reader keeps its code; a new one takes the next
    op.create_index(
        "uq_rfid_readers_code",
        "rfid_readers",
        ["code"],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )
    op.create_table(
        "rfid_antennas",
        sa.Column("reader_id", sa.Uuid(), nullable=False),
        sa.Column("antenna", sa.SmallInteger(), nullable=False),
        sa.Column("lane_id", sa.Uuid(), nullable=True),
        sa.Column("min_rssi", sa.Float(), server_default=sa.text("-65"), nullable=False),
        sa.CheckConstraint("antenna BETWEEN 1 AND 16", name=op.f("ck_rfid_antennas_antenna")),
        sa.CheckConstraint("min_rssi BETWEEN -100 AND 0", name=op.f("ck_rfid_antennas_min_rssi")),
        sa.ForeignKeyConstraint(
            ["reader_id"],
            ["rfid_readers.id"],
            name=op.f("fk_rfid_antennas_reader_id_rfid_readers"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["lane_id"], ["lanes.id"], name=op.f("fk_rfid_antennas_lane_id_lanes")
        ),
        sa.PrimaryKeyConstraint("reader_id", "antenna", name=op.f("pk_rfid_antennas")),
    )


def downgrade() -> None:
    op.drop_table("rfid_antennas")
    op.drop_index("uq_rfid_readers_code", table_name="rfid_readers")
    op.drop_table("rfid_readers")

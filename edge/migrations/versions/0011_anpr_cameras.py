"""anpr_cameras: the lanes' plate cameras (CCTV over RTSP), set on the web app's Kamera ANPR page

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-15 19:00:00

One camera per lane; a lane with none keeps the config's anpr_camera (a recorded video in dev). The
edge checks this table every few seconds (ADR 0004). The password is stored encrypted by the edge
(password_enc = nonce || ciphertext || tag, AES-256-GCM, the row id bound): the web app never
holds it. Not a contract table: no outbox trigger.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0011"
down_revision: str | Sequence[str] | None = "0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

NOW = sa.text("now()")


def upgrade() -> None:
    op.create_table(
        "anpr_cameras",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("lane_id", sa.Uuid(), nullable=False),
        sa.Column("host", sa.Text(), nullable=False),
        sa.Column("port", sa.Integer(), server_default=sa.text("554"), nullable=False),
        sa.Column("username", sa.Text(), nullable=False),
        sa.Column("password_enc", sa.LargeBinary(), nullable=True),
        sa.Column("channel", sa.Integer(), server_default=sa.text("101"), nullable=False),
        sa.Column("enabled", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_by", sa.Uuid(), nullable=True),
        sa.CheckConstraint("port BETWEEN 1 AND 65535", name=op.f("ck_anpr_cameras_port")),
        sa.CheckConstraint("channel IN (101, 102)", name=op.f("ck_anpr_cameras_channel")),
        sa.ForeignKeyConstraint(
            ["lane_id"], ["lanes.id"], name=op.f("fk_anpr_cameras_lane_id_lanes")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_anpr_cameras")),
    )
    alive = sa.text("deleted_at IS NULL")
    op.create_index(
        "uq_anpr_cameras_code", "anpr_cameras", ["code"], unique=True, postgresql_where=alive
    )
    op.create_index(
        "uq_anpr_cameras_lane", "anpr_cameras", ["lane_id"], unique=True, postgresql_where=alive
    )


def downgrade() -> None:
    op.drop_index("uq_anpr_cameras_lane", table_name="anpr_cameras")
    op.drop_index("uq_anpr_cameras_code", table_name="anpr_cameras")
    op.drop_table("anpr_cameras")

"""gate_photos: one gate CCTV photo per pass, waiting for agen-lokasi

Revision ID: 0026
Revises: 0025
Create Date: 2026-12-21 12:00:00

The edge grabs a frame of the gate CCTV when the barrier opens at gate-in and at gate-out
(spbe_edge/foto_gate.py) and keeps it as a WebP file in cctv.foto_dir. agen-lokasi lists the
unsent rows over the serah API, posts each to the cloud (bpt spbe.unggah_foto) and acks it, which
sets sent_at and deletes the file. Not a contract table: no outbox trigger.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0026"
down_revision: str | Sequence[str] | None = "0025"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "gate_photos",
        sa.Column("photo_id", sa.Uuid(), nullable=False),
        sa.Column("visit_id", sa.Uuid(), nullable=False),
        sa.Column("jenis", sa.Text(), nullable=False),
        sa.Column("sha256", sa.Text(), nullable=False),
        sa.Column("path", sa.Text(), nullable=False),
        sa.Column("size", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("jenis IN ('masuk', 'keluar')", name=op.f("ck_gate_photos_jenis")),
        sa.PrimaryKeyConstraint("photo_id", name=op.f("pk_gate_photos")),
    )
    op.create_index(
        "ix_gate_photos_unsent",
        "gate_photos",
        ["created_at"],
        postgresql_where=sa.text("sent_at IS NULL"),
    )


def downgrade() -> None:
    op.drop_index("ix_gate_photos_unsent", table_name="gate_photos")
    op.drop_table("gate_photos")

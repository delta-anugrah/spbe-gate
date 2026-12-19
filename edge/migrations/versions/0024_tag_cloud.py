"""RFID tags go to the cloud first: rfid_tags.cloud_confirmed_at, when the cloud accepted the tag

Revision ID: 0024
Revises: 0023
Create Date: 2026-12-19 09:00:00

The web app registers a tag through agen-lokasi (`daftar_tag`) before it stores it, and stamps
this column when the cloud answers `baru` or `sudah`; the master pull (inbox_master) stamps the
tags it brings. A tag made here before this change stays NULL until the Developer's one-time
upload (Tag RFID, "Kirim tag lama ke cloud") confirms it; the gate still opens on it by EPC
meanwhile. Not a contract table: no outbox trigger. Downgrade drops the column.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0024"
down_revision: str | Sequence[str] | None = "0023"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "rfid_tags", sa.Column("cloud_confirmed_at", sa.DateTime(timezone=True), nullable=True)
    )


def downgrade() -> None:
    op.drop_column("rfid_tags", "cloud_confirmed_at")

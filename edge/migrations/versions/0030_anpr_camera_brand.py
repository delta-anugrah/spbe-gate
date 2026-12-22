"""anpr_cameras.brand: the camera's maker, which sets its RTSP and picture addresses

Revision ID: 0030
Revises: 0029
Create Date: 2026-12-22 19:00:00

hikvision (Streaming/Channels/101, ISAPI picture) or dahua (cam/realmonitor subtype 0/1,
cgi-bin/snapshot.cgi). channel keeps its Hikvision numbers, 101 main and 102 sub, for both. Existing
rows are Hikvision, as every camera was before this column. Not a contract table: no outbox
trigger. Downgrade drops the column.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0030"
down_revision: str | Sequence[str] | None = "0029"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "anpr_cameras",
        sa.Column("brand", sa.Text(), server_default=sa.text("'hikvision'"), nullable=False),
    )
    op.create_check_constraint(
        op.f("ck_anpr_cameras_brand"), "anpr_cameras", "brand IN ('hikvision', 'dahua')"
    )


def downgrade() -> None:
    op.drop_constraint(op.f("ck_anpr_cameras_brand"), "anpr_cameras", type_="check")
    op.drop_column("anpr_cameras", "brand")

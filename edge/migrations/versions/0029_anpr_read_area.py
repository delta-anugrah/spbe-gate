"""anpr_cameras.read_area: the part of the picture the plate read looks at

Revision ID: 0029
Revises: 0028
Create Date: 2026-12-22 12:00:00

Set on the Kamera ANPR page as fractions of the frame ({"x", "y", "w", "h"}, each 0-1), so it
holds at any resolution; null reads the whole picture, as before this column. The detector sees
only this part, so the camera's clock, the truck's lettering and signs elsewhere cost no OCR on a
site PC's Celeron. Not a contract table: no outbox trigger. Downgrade drops the column.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

# revision identifiers, used by Alembic.
revision: str = "0029"
down_revision: str | Sequence[str] | None = "0028"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("anpr_cameras", sa.Column("read_area", JSONB(), nullable=True))


def downgrade() -> None:
    op.drop_column("anpr_cameras", "read_area")

"""BAST photos: visits.bast_photo (one path) becomes visits.bast_photos (a list of paths)

Revision ID: 0019
Revises: 0018
Create Date: 2026-12-17 15:00:00

The Petugas Administrasi may photograph a BAST in several pages (Abel 2026-12-17). The upgrade
moves an existing photo into the list; an empty list is the manual form or no BAST yet. Downgrade
keeps the first photo of each visit and drops the rest (the files stay under the data dir). Not a
contract column: no outbox change.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0019"
down_revision: str | Sequence[str] | None = "0018"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "visits",
        sa.Column("bast_photos", sa.ARRAY(sa.Text()), server_default="{}", nullable=False),
    )
    op.execute("UPDATE visits SET bast_photos = ARRAY[bast_photo] WHERE bast_photo IS NOT NULL")
    op.drop_column("visits", "bast_photo")


def downgrade() -> None:
    op.add_column("visits", sa.Column("bast_photo", sa.Text(), nullable=True))
    op.execute("UPDATE visits SET bast_photo = bast_photos[1]")  # null for an empty list
    op.drop_column("visits", "bast_photos")

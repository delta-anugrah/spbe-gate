"""rfid_tags.side: the side of the truck a tag is stuck on, SOPIR (driver's) or KENEK (co-driver's)

Revision ID: 0034
Revises: 0033
Create Date: 2026-12-22 23:00:00

Named from the truck itself, so it never flips with where the reader stands (Abel 2026-12-22).
The web app stores it with Pasang tag and refuses a second ACTIVE tag on the same side; the
master pull stores the cloud row's `sisi`. Existing tags stay NULL ("Sisi belum diisi"). Not a
contract table: no outbox trigger. Downgrade drops the column.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0034"
down_revision: str | Sequence[str] | None = "0033"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("rfid_tags", sa.Column("side", sa.Text(), nullable=True))
    op.create_check_constraint(
        op.f("ck_rfid_tags_side"), "rfid_tags", "side IN ('SOPIR', 'KENEK')"
    )


def downgrade() -> None:
    op.drop_constraint(op.f("ck_rfid_tags_side"), "rfid_tags", type_="check")
    op.drop_column("rfid_tags", "side")

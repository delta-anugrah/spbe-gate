"""gate_settings: "Plat dari RFID" on by default, also on a PC already installed

Revision ID: 0036
Revises: 0035
Create Date: 2026-12-25 01:00:00

The tag is worth more than a plate the camera may misread (Abel 2026-12-25), so every site starts
with it on; a Developer can still switch it off on Setelan Gate. A row rather than a new meaning
of "no row", which stays off for every key. Downgrade removes the row: off, as before.
"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0036"
down_revision: str | Sequence[str] | None = "0035"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        "INSERT INTO gate_settings (key, enabled) VALUES ('plate_from_rfid', true) "
        "ON CONFLICT (key) DO UPDATE SET enabled = true, updated_at = now(), updated_by = NULL"
    )


def downgrade() -> None:
    op.execute("DELETE FROM gate_settings WHERE key = 'plate_from_rfid'")

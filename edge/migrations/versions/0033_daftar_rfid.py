"""the gate keeper registers a truck's RFID tag on the Daftar RFID page (feature `daftar-rfid`)

Revision ID: 0033
Revises: 0032
Create Date: 2026-12-22 20:30:00

Abel 2026-12-22: the gate keeper must know where a tag is registered, and may hold it up to any
reader, IN, OUT or the desk. GATE_KEEPER gets `daftar-rfid` EDIT: Pasang tag only (PUT); Tag
hilang stays the Developer's tag-rfid. The cloud still refuses a truck that already has a tag.
Downgrade takes the row away only if this migration gave it.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0033"
down_revision: str | Sequence[str] | None = "0032"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

FEATURE = "daftar-rfid"
GRANTED = "grants_0033"  # sync_state: set when this migration added the row


def upgrade() -> None:
    conn = op.get_bind()
    given = conn.execute(
        sa.text(
            "INSERT INTO role_permissions (role, feature, level) "
            f"SELECT code, '{FEATURE}', 'EDIT' FROM roles WHERE code = 'GATE_KEEPER' "
            "ON CONFLICT DO NOTHING RETURNING role"
        )
    ).first()
    if given:
        conn.execute(sa.text(f"INSERT INTO sync_state (key, value) VALUES ('{GRANTED}', '1')"))


def downgrade() -> None:
    op.execute(
        f"DELETE FROM role_permissions WHERE role = 'GATE_KEEPER' AND feature = '{FEATURE}' "
        f"AND EXISTS (SELECT 1 FROM sync_state WHERE key = '{GRANTED}')"
    )
    op.execute(f"DELETE FROM sync_state WHERE key = '{GRANTED}'")

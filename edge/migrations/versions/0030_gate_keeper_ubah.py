"""the gate keeper edits a document (dokumen's ubah action); cancel stays as it was

Revision ID: 0030
Revises: 0029
Create Date: 2026-12-22 18:00:00

shortcut: gate keeper edits SPA/LO until the cloud's Admin SPBE fills every field, Abel 2026-12-22;
see bpt docs/TODO.md. A SPA/LO from the cloud may come without its vehicle or qty, and since 0022
no one but a Developer could complete it on the tablet. GATE_KEEPER gets `ubah` on top of its
dokumen VIEW (0022); `batal` is not given. Fresh installs get it too, since they run every
migration. Downgrade takes the action away only if this migration gave it (a Developer may have
ticked it on Peran & Akses before).
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0030"
down_revision: str | Sequence[str] | None = "0029"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

GRANTED = "grants_0030"  # sync_state: set when this migration added the action


def upgrade() -> None:
    conn = op.get_bind()
    given = conn.execute(
        sa.text(
            "INSERT INTO role_actions (role, feature, action) "
            "SELECT code, 'dokumen', 'ubah' FROM roles WHERE code = 'GATE_KEEPER' "
            "ON CONFLICT DO NOTHING RETURNING role"
        )
    ).first()
    if given:
        conn.execute(sa.text(f"INSERT INTO sync_state (key, value) VALUES ('{GRANTED}', '1')"))


def downgrade() -> None:
    op.execute(
        "DELETE FROM role_actions WHERE role = 'GATE_KEEPER' AND feature = 'dokumen' "
        f"AND action = 'ubah' AND EXISTS (SELECT 1 FROM sync_state WHERE key = '{GRANTED}')"
    )
    op.execute(f"DELETE FROM sync_state WHERE key = '{GRANTED}'")

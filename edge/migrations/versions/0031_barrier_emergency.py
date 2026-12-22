"""role_actions: the gate keeper may use Palang Darurat (action barrier_emergency)

Revision ID: 0031
Revises: 0030
Create Date: 2026-12-22 18:00:00

The gate page's emergency barrier button (docs/superpowers/2026-12-22-palang-darurat-design.md)
shows only with the action on the page's feature: gate and gate-langsung. A Developer holds every
action already. Downgrade removes the rows this action names.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0031"
down_revision: str | Sequence[str] | None = "0030"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

FEATURES = ("gate", "gate-langsung")


def upgrade() -> None:
    conn = op.get_bind()
    for feature in FEATURES:
        conn.execute(
            sa.text(
                "INSERT INTO role_actions (role, feature, action) "
                "SELECT code, :f, 'barrier_emergency' FROM roles WHERE code = 'GATE_KEEPER' "
                "ON CONFLICT DO NOTHING"
            ),
            {"f": feature},
        )


def downgrade() -> None:
    op.execute("DELETE FROM role_actions WHERE action = 'barrier_emergency'")

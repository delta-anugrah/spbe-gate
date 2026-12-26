"""the gate keeper's menu without Skid tank, Truk agen and Plat (disabled_features)

Revision ID: 0038
Revises: 0037
Create Date: 2026-12-25 10:30:00

Abel 2026-12-25: the menu had 12 to 14 pages, and these three are not gate work: two pictures that
save nothing and a camera test. Switched off like a Developer would on Setelan Gate, tab Halaman:
a Developer still sees them marked Nonaktif and can switch them on again there. Downgrade takes a
row away only if this migration put it there.
"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0038"
down_revision: str | Sequence[str] | None = "0037"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SWITCHED_OFF = "pages_off_0038"  # sync_state: the pages this migration switched off


def upgrade() -> None:
    op.execute(
        "WITH off AS (INSERT INTO disabled_features (feature) "
        "VALUES ('skid-tank'), ('truk-agen'), ('plat') ON CONFLICT DO NOTHING RETURNING feature) "
        f"INSERT INTO sync_state (key, value) SELECT '{SWITCHED_OFF}', string_agg(feature, ' ') "
        "FROM off HAVING count(*) > 0"
    )


def downgrade() -> None:
    op.execute(
        "DELETE FROM disabled_features WHERE feature = ANY (SELECT unnest(string_to_array(value, "
        f"' ')) FROM sync_state WHERE key = '{SWITCHED_OFF}')"
    )
    op.execute(f"DELETE FROM sync_state WHERE key = '{SWITCHED_OFF}'")

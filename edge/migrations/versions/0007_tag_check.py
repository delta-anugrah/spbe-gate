"""gate_settings: switch tag_check (a swapped RFID tag holds the vehicle, even in warn mode)

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-13 14:30:00
"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0007"
down_revision: str | Sequence[str] | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OLD = "'doc_check', 'cargo_check', 'exit_check', 'kir_check', 'live_gate'"
NEW = f"{OLD}, 'tag_check'"


def upgrade() -> None:
    op.drop_constraint(op.f("ck_gate_settings_key"), "gate_settings", type_="check")
    op.create_check_constraint(op.f("ck_gate_settings_key"), "gate_settings", f"key IN ({NEW})")


def downgrade() -> None:
    op.execute("DELETE FROM gate_settings WHERE key = 'tag_check'")
    op.drop_constraint(op.f("ck_gate_settings_key"), "gate_settings", type_="check")
    op.create_check_constraint(op.f("ck_gate_settings_key"), "gate_settings", f"key IN ({OLD})")

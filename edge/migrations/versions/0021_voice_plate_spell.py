"""plate spelled aloud: gate_settings key voice_plate_spell (off by default)

Revision ID: 0021
Revises: 0020
Create Date: 2026-12-17 18:00:00

Lane IN spells the plate the ANPR read, one clip per character, when a Developer switches on
voice_plate_spell (Setelan Gate "Bacakan plat nomor (gate masuk)"; Abel 2026-12-17). No row is off,
so the upgrade only widens the CHECK constraint. Downgrade deletes the row, whatever the Developer
saved in it, and restores the 0018 constraint. Not a contract table: no outbox trigger.
"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0021"
down_revision: str | Sequence[str] | None = "0020"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OLD = (  # the 0018 list
    "'doc_check', 'cargo_check', 'exit_check', 'kir_check', 'live_gate', 'tag_check', "
    "'voice_rfid', 'voice_plate', 'voice_doc', 'voice_face', 'voice_gate', "
    "'manager_hold', 'facility_check', 'crew_check', 'sop_exit', 'gi_cloud', 'facility_ready', "
    "'voice_apd', 'voice_facility', 'exit_plate_check'"
)
NEW = OLD + ", 'voice_plate_spell'"


def upgrade() -> None:
    op.drop_constraint(op.f("ck_gate_settings_key"), "gate_settings", type_="check")
    op.create_check_constraint(op.f("ck_gate_settings_key"), "gate_settings", f"key IN ({NEW})")


def downgrade() -> None:
    op.execute("DELETE FROM gate_settings WHERE key = 'voice_plate_spell'")
    op.drop_constraint(op.f("ck_gate_settings_key"), "gate_settings", type_="check")
    op.create_check_constraint(op.f("ck_gate_settings_key"), "gate_settings", f"key IN ({OLD})")

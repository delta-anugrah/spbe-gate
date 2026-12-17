"""exit plate check: gate_settings key exit_plate_check (off by default)

Revision ID: 0018
Revises: 0017
Create Date: 2026-12-17 13:00:00

The exit lane identifies a vehicle by its RFID tag alone unless a Developer switches on
exit_plate_check (Setelan Gate "Cek plat di gate keluar"; Abel 2026-12-17). No row is off, so the
upgrade only widens the CHECK constraint. Downgrade deletes the row, whatever the Developer saved
in it, and restores the 0017 constraint. Not a contract table: no outbox trigger.
"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0018"
down_revision: str | Sequence[str] | None = "0017"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OLD = (  # the 0017 list
    "'doc_check', 'cargo_check', 'exit_check', 'kir_check', 'live_gate', 'tag_check', "
    "'voice_rfid', 'voice_plate', 'voice_doc', 'voice_face', 'voice_gate', "
    "'manager_hold', 'facility_check', 'crew_check', 'sop_exit', 'gi_cloud', 'facility_ready', "
    "'voice_apd', 'voice_facility'"
)
NEW = OLD + ", 'exit_plate_check'"


def upgrade() -> None:
    op.drop_constraint(op.f("ck_gate_settings_key"), "gate_settings", type_="check")
    op.create_check_constraint(op.f("ck_gate_settings_key"), "gate_settings", f"key IN ({NEW})")


def downgrade() -> None:
    op.execute("DELETE FROM gate_settings WHERE key = 'exit_plate_check'")
    op.drop_constraint(op.f("ck_gate_settings_key"), "gate_settings", type_="check")
    op.create_check_constraint(op.f("ck_gate_settings_key"), "gate_settings", f"key IN ({OLD})")

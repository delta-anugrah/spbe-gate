"""gate voice prompts: two more switches, voice_apd and voice_facility (on by default)

Revision ID: 0017
Revises: 0016
Create Date: 2026-12-17 12:00:00

gate_settings takes voice_apd (the clip "APD lengkap") and voice_facility (the clip "fasilitas
bongkar siap"), seeded on; a row a Developer already saved is kept. Downgrade deletes the two rows,
whatever the Developer saved in them (as 0015 does), and restores the 0016 constraint. Not a
contract table: no outbox trigger.
"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0017"
down_revision: str | Sequence[str] | None = "0016"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

VOICE = ("voice_apd", "voice_facility")
OLD = (  # the 0016 list
    "'doc_check', 'cargo_check', 'exit_check', 'kir_check', 'live_gate', 'tag_check', "
    "'voice_rfid', 'voice_plate', 'voice_doc', 'voice_face', 'voice_gate', "
    "'manager_hold', 'facility_check', 'crew_check', 'sop_exit', 'gi_cloud', 'facility_ready'"
)
NEW = OLD + "".join(f", '{key}'" for key in VOICE)
VOICE_IN = ", ".join(f"'{key}'" for key in VOICE)


def upgrade() -> None:
    op.drop_constraint(op.f("ck_gate_settings_key"), "gate_settings", type_="check")
    op.create_check_constraint(op.f("ck_gate_settings_key"), "gate_settings", f"key IN ({NEW})")
    rows = ", ".join(f"('{key}', true)" for key in VOICE)
    op.execute(
        f"INSERT INTO gate_settings (key, enabled) VALUES {rows} ON CONFLICT (key) DO NOTHING"
    )


def downgrade() -> None:
    op.execute(f"DELETE FROM gate_settings WHERE key IN ({VOICE_IN})")
    op.drop_constraint(op.f("ck_gate_settings_key"), "gate_settings", type_="check")
    op.create_check_constraint(op.f("ck_gate_settings_key"), "gate_settings", f"key IN ({OLD})")

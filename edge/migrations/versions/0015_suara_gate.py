"""gate voice prompts: five voice switches (on by default) and where the clips play (audio_output)

Revision ID: 0015
Revises: 0014
Create Date: 2026-12-16 18:00:00

gate_settings takes voice_rfid, voice_plate, voice_doc, voice_face, voice_gate, seeded on; a row a
Developer already saved is kept. audio_output is one row (id 1): tablet, gate (the mini PC's
speaker) or both; a missing row reads as tablet. Not a contract table: no outbox trigger.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0015"
down_revision: str | Sequence[str] | None = "0014"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

VOICE = ("voice_rfid", "voice_plate", "voice_doc", "voice_face", "voice_gate")
OLD = "'doc_check', 'cargo_check', 'exit_check', 'kir_check', 'live_gate', 'tag_check'"
NEW = OLD + "".join(f", '{key}'" for key in VOICE)
VOICE_IN = ", ".join(f"'{key}'" for key in VOICE)


def upgrade() -> None:
    op.drop_constraint(op.f("ck_gate_settings_key"), "gate_settings", type_="check")
    op.create_check_constraint(op.f("ck_gate_settings_key"), "gate_settings", f"key IN ({NEW})")
    rows = ", ".join(f"('{key}', true)" for key in VOICE)
    op.execute(
        f"INSERT INTO gate_settings (key, enabled) VALUES {rows} ON CONFLICT (key) DO NOTHING"
    )
    op.create_table(
        "audio_output",
        sa.Column("id", sa.SmallInteger(), server_default=sa.text("1"), nullable=False),
        sa.Column("output", sa.Text(), server_default=sa.text("'tablet'"), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("updated_by", sa.Uuid(), nullable=True),
        sa.CheckConstraint("id = 1", name=op.f("ck_audio_output_one_row")),
        sa.CheckConstraint(
            "output IN ('tablet', 'gate', 'both')", name=op.f("ck_audio_output_output")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_audio_output")),
    )


def downgrade() -> None:
    op.drop_table("audio_output")
    op.execute(f"DELETE FROM gate_settings WHERE key IN ({VOICE_IN})")
    op.drop_constraint(op.f("ck_gate_settings_key"), "gate_settings", type_="check")
    op.create_check_constraint(op.f("ck_gate_settings_key"), "gate_settings", f"key IN ({OLD})")

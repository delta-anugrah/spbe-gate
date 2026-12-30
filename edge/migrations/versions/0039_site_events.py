"""gate events: site_events, event_photos and the event_log switch (off without a row)

Revision ID: 0039
Revises: 0038
Create Date: 2026-12-29 10:00:00

What the gate's sensors see, beside the lanes (design 2026-12-29-gate-events). Two new tables and
the gate_settings key; no trigger, column or other check changes. Downgrade drops both tables.
"""

from collections.abc import Sequence
from typing import Any

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0039"
down_revision: str | Sequence[str] | None = "0038"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OLD_KEYS = (  # the 0028 list
    "'doc_check', 'cargo_check', 'exit_check', 'kir_check', 'live_gate', 'tag_check', "
    "'voice_rfid', 'voice_plate', 'voice_doc', 'voice_face', 'voice_gate', "
    "'manager_hold', 'facility_check', 'crew_check', 'sop_exit', 'gi_cloud', 'facility_ready', "
    "'voice_apd', 'voice_facility', 'exit_plate_check', 'voice_plate_spell', "
    "'tablet_register', 'plate_from_rfid'"
)


def _keys(keys: str) -> None:
    op.drop_constraint(op.f("ck_gate_settings_key"), "gate_settings", type_="check")
    op.create_check_constraint(op.f("ck_gate_settings_key"), "gate_settings", f"key IN ({keys})")


def _time(name: str, **kw: Any) -> sa.Column[Any]:
    return sa.Column(name, sa.DateTime(timezone=True), **kw)


def upgrade() -> None:
    op.create_table(
        "site_events",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("code", sa.Text(), nullable=False),
        _time("at", nullable=False),
        _time("until"),
        sa.Column("lane", sa.Text()),
        sa.Column("attempt_id", sa.Uuid()),
        sa.Column("visit_id", sa.Uuid()),
        sa.Column("source_id", sa.Text(), nullable=False),
        sa.Column("data", postgresql.JSONB(), nullable=False),
        sa.Column("revision", sa.Integer(), server_default=sa.text("1"), nullable=False),
        _time("created_at", server_default=sa.func.now(), nullable=False),
        _time("sent_at"),
        sa.Column("result", sa.Text()),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_site_events")),
        sa.UniqueConstraint("source_id", name=op.f("uq_site_events_source_id")),
    )
    op.create_table(
        "event_photos",
        sa.Column("photo_id", sa.Uuid(), nullable=False),
        sa.Column("event_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("sha256", sa.Text(), nullable=False),
        sa.Column("path", sa.Text(), nullable=False),
        sa.Column("size", sa.Integer(), nullable=False),
        _time("created_at", server_default=sa.func.now(), nullable=False),
        _time("sent_at"),
        sa.CheckConstraint("kind IN ('cctv', 'plate')", name=op.f("ck_event_photos_kind")),
        sa.PrimaryKeyConstraint("photo_id", name=op.f("pk_event_photos")),
    )
    for table in ("site_events", "event_photos"):
        op.create_index(
            f"ix_{table}_unsent",
            table,
            ["created_at"],
            postgresql_where=sa.text("sent_at IS NULL"),
        )
    _keys(OLD_KEYS + ", 'event_log'")


def downgrade() -> None:
    op.execute("DELETE FROM gate_settings WHERE key = 'event_log'")
    _keys(OLD_KEYS)
    op.drop_table("event_photos")
    op.drop_table("site_events")

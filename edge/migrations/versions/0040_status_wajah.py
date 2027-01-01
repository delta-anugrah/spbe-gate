"""crews to the cloud with their Face ID status (kontrak-spbe-v1 section 4.9, 2026-12-31)

Revision ID: 0040
Revises: 0039
Create Date: 2026-12-31 16:30:00

- the crews payload gains `face_registered` (this PC holds a face of the crew) and `face_at` (when
  it said so). A status only: no template, photo or score leaves the PC.
- a face taken or deleted queues its crew, whoever made the crew; a crew the cloud sent down is
  queued too (`spbe.dari_awan` stops only the writes of the master inbox itself).
- every live crew is queued once, so the cloud knows who has no face yet.

Deploy the bpt cloud that takes both keys (v0.0.166) first: an older one refuses the crews.
"""

import importlib.util
from collections.abc import Sequence
from pathlib import Path
from types import ModuleType

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0040"
down_revision: str | Sequence[str] | None = "0039"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ROLE = "'role', x.role,"  # only the crews SELECT has it
STATUS = (
    "'role', x.role, 'face_registered', EXISTS (SELECT 1 FROM face_templates f "
    "WHERE f.crew_id = x.id AND f.deleted_at IS NULL), "
    "'face_at', outbox_waktu(clock_timestamp()),"
)


def _v28() -> ModuleType:
    path = Path(__file__).with_name("0028_daftar_tablet.py")
    spec = importlib.util.spec_from_file_location("outbox_0028", path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def upgrade() -> None:
    old = _v28()._outbox_data(crews=True)
    assert old.count(ROLE) == 1, "0028's crews SELECT changed: update 0040"
    op.execute(old.replace(ROLE, STATUS))
    op.execute("""
CREATE FUNCTION outbox_wajah() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  INSERT INTO outbox (event_id, kind, payload)
    SELECT outbox_uuid7(), 'crews', outbox_data('crews', c.crew_id)
    FROM (SELECT DISTINCT crew_id FROM changed) c;
  RETURN NULL;
END $$""")
    # per statement: an enrolment writes several templates, and one row says enough
    for name, event, table in (
        ("outbox_wajah_isi", "INSERT", "NEW"),
        ("outbox_wajah_ubah", "UPDATE", "NEW"),
        ("outbox_wajah_hapus", "DELETE", "OLD"),
    ):
        op.execute(
            f"CREATE TRIGGER {name} AFTER {event} ON face_templates "
            f"REFERENCING {table} TABLE AS changed "
            "FOR EACH STATEMENT EXECUTE FUNCTION outbox_wajah()"
        )
    op.execute(
        "INSERT INTO outbox (event_id, kind, payload) "
        "SELECT outbox_uuid7(), 'crews', outbox_data('crews', id) FROM crews "
        "WHERE deleted_at IS NULL ORDER BY created_at, id"
    )


def downgrade() -> None:
    for name in ("outbox_wajah_isi", "outbox_wajah_ubah", "outbox_wajah_hapus"):
        op.execute(f"DROP TRIGGER {name} ON face_templates")
    op.execute("DROP FUNCTION outbox_wajah()")
    op.execute(_v28()._outbox_data(crews=True))
    # an older cloud refuses the two keys, and it knows these crews already
    op.execute(
        "UPDATE outbox SET payload = payload - 'face_registered' - 'face_at' "
        "WHERE sent_at IS NULL AND kind = 'crews'"
    )

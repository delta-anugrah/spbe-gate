"""registration from the tablet: crews to the cloud again, the cloud's and the plate switches
(spec bpt 2026-12-22-daftar-tablet-design)

Revision ID: 0027
Revises: 0026
Create Date: 2026-12-22 12:00:00

- crews reach the outbox again (contract C3, kontrak-spbe-v1 section 4.9 revived): the trigger 0004
  dropped comes back, a hard delete is refused like on the five tables (0008), and the payload
  carries the name, never the licence number or a face. Rows already stored stay unsent: only a
  crew made or changed from now on goes up. outbox_isi_awal (`/v1/outbox/resends`) fills them too.
- gate_settings keys `tablet_register` (the cloud's "Daftar dari tablet", stored by the master
  inbox) and `plate_from_rfid` (Setelan Gate "Plat dari RFID"); no row is off.
- the gate keeper holds the Daftar Baru page (feature `daftar-baru`), open only while
  tablet_register is on (apps/web features.ts SWITCHED).
"""

import importlib.util
from collections.abc import Sequence
from pathlib import Path
from types import ModuleType

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0027"
down_revision: str | Sequence[str] | None = "0026"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

FIVE = ("companies", "vehicles", "documents", "visits", "overrides")
SIX = ("companies", "vehicles", "crews", "documents", "visits", "overrides")  # parents first
OLD_KEYS = (  # the 0021 list
    "'doc_check', 'cargo_check', 'exit_check', 'kir_check', 'live_gate', 'tag_check', "
    "'voice_rfid', 'voice_plate', 'voice_doc', 'voice_face', 'voice_gate', "
    "'manager_hold', 'facility_check', 'crew_check', 'sop_exit', 'gi_cloud', 'facility_ready', "
    "'voice_apd', 'voice_facility', 'exit_plate_check', 'voice_plate_spell'"
)
NEW_KEYS = OLD_KEYS + ", 'tablet_register', 'plate_from_rfid'"
FEATURE = "daftar-baru"


def _load(name: str) -> ModuleType:
    path = Path(__file__).with_name(name)
    spec = importlib.util.spec_from_file_location(path.stem, path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _crews(v4: ModuleType) -> str:
    """0003's crews SELECT with the cleaned name (0004's rule) and no licence number."""
    old = v4._v3().BRANCHES["crews"]
    name = v4.DRIVER_NAME.replace("cr.name", "x.name")
    new = old.replace("'code', x.code,", f"'code', x.code, 'name', {name},")
    assert new != old and "license_no" not in new, "0003's crews SELECT changed: update 0027"
    return str(new)


def _outbox_data(*, crews: bool) -> str:
    """0013's function (its documents SELECT), plus crews when asked."""
    v4, v13 = _load("0004_outbox_lima_jenis.py"), _load("0013_dokumen_cloud.py")
    branches = v4._branches(v4._v3())
    tail = v13.TAIL
    branches["documents"] = branches["documents"].replace(
        tail, tail.replace(")\n", v13.EXTRA + "\n", 1)
    )
    if crews:
        branches["crews"] = _crews(v4)
    return str(v4._outbox_data(branches))


def _isi_awal(tables: Sequence[str]) -> str:
    # 0013's stub-company skip; quotes doubled in SQL
    skip_stub = "FROM %I WHERE created_at <> ''2000-01-01T00:00:00Z'' ORDER BY"
    return str(_load("0004_outbox_lima_jenis.py")._isi_awal(tables)).replace(
        "FROM %I ORDER BY", skip_stub
    )


def _kinds(tables: Sequence[str]) -> None:
    kinds = ", ".join(f"'{k}'" for k in tables)
    op.drop_constraint(op.f("ck_outbox_unsent_kind"), "outbox", type_="check")
    op.create_check_constraint(
        op.f("ck_outbox_unsent_kind"), "outbox", f"sent_at IS NOT NULL OR kind IN ({kinds})"
    )


def _keys(keys: str) -> None:
    op.drop_constraint(op.f("ck_gate_settings_key"), "gate_settings", type_="check")
    op.create_check_constraint(op.f("ck_gate_settings_key"), "gate_settings", f"key IN ({keys})")


def upgrade() -> None:
    op.execute(_outbox_data(crews=True))
    op.execute(_isi_awal(SIX))
    _kinds(SIX)
    op.execute(
        "CREATE TRIGGER outbox_tulis AFTER INSERT OR UPDATE ON crews "
        "FOR EACH ROW EXECUTE FUNCTION outbox_tulis()"
    )
    op.execute(
        "CREATE TRIGGER outbox_hapus BEFORE DELETE ON crews "
        "FOR EACH STATEMENT EXECUTE FUNCTION outbox_tolak_hapus()"
    )
    _keys(NEW_KEYS)
    op.execute(
        "INSERT INTO role_permissions (role, feature, level) "
        f"SELECT code, '{FEATURE}', 'EDIT' FROM roles WHERE code = 'GATE_KEEPER' "
        "ON CONFLICT DO NOTHING"
    )


def downgrade() -> None:
    op.execute(f"DELETE FROM role_permissions WHERE feature = '{FEATURE}'")
    op.execute("DELETE FROM gate_settings WHERE key IN ('tablet_register', 'plate_from_rfid')")
    _keys(OLD_KEYS)
    op.execute("DROP TRIGGER outbox_hapus ON crews")
    op.execute("DROP TRIGGER outbox_tulis ON crews")
    # unsent crews rows would break the five-kind check: they never leave the PC, as in 0004
    op.execute("UPDATE outbox SET sent_at = now() WHERE sent_at IS NULL AND kind = 'crews'")
    _kinds(FIVE)
    op.execute(_isi_awal(FIVE))
    op.execute(_outbox_data(crews=False))

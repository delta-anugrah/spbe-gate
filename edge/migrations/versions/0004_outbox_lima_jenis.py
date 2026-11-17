"""outbox: five kinds for bpt, the visit's driver_name (bpt contract v1, section 11, 2026-11-17)

Revision ID: 0004
Revises: 0003
Create Date: 2026-11-17 12:00:00

The cloud keeps visits, overrides, vehicles, companies and documents; a visit carries its crew's
name as `driver_name` and nothing else of the crew. transactions, unloading_params, qc_samplings
and crews stop enqueueing, and their unsent outbox rows are marked sent so they never leave the PC.
"""

import importlib.util
from collections.abc import Sequence
from pathlib import Path
from types import ModuleType

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0004"
down_revision: str | Sequence[str] | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

KIRIM = ("companies", "vehicles", "documents", "visits", "overrides")  # parents first
BERHENTI = ("transactions", "unloading_params", "qc_samplings", "crews")

# The cloud refuses <, > and control characters (teks-tidak-aman) and takes 1..100 characters: a
# crew name the edge stored before its form checks would otherwise park the whole visit.
DRIVER_NAME = (
    r"NULLIF(left(btrim(regexp_replace(cr.name, '[<>\x01-\x1f\x7f-\x9f  ]', '', 'g')), 100), '')"
)


def _v3() -> ModuleType:
    """0003, whose unchanged branches and functions this one reuses (one source per SELECT)."""
    path = Path(__file__).with_name("0003_outbox_bpt.py")
    spec = importlib.util.spec_from_file_location("outbox_0003", path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _branches(v3: ModuleType) -> dict[str, str]:
    visits = v3.BRANCHES["visits"].replace(
        "'crew_code', cr.code)", f"'crew_code', cr.code, 'driver_name', {DRIVER_NAME})"
    )
    assert visits != v3.BRANCHES["visits"], "0003's visits SELECT changed: update 0004"
    return {k: visits if k == "visits" else v3.BRANCHES[k] for k in KIRIM}


def _outbox_data(branches: dict[str, str]) -> str:
    cases = "\n".join(f"    WHEN '{kind}' THEN{sql};" for kind, sql in branches.items())
    return f"""
CREATE OR REPLACE FUNCTION outbox_data(kind text, id uuid) RETURNS jsonb
  LANGUAGE plpgsql STABLE AS $$
DECLARE res jsonb;
BEGIN
  CASE $1
{cases}
    ELSE RAISE EXCEPTION 'outbox_data: %', $1;
  END CASE;
  RETURN res;
END $$"""


def _isi_awal(tables: Sequence[str]) -> str:
    daftar = ", ".join(f"'{t}'" for t in tables)
    return f"""
CREATE OR REPLACE FUNCTION outbox_isi_awal() RETURNS void LANGUAGE plpgsql AS $$
DECLARE t text;
BEGIN
  FOREACH t IN ARRAY ARRAY[{daftar}] LOOP
    EXECUTE format('INSERT INTO outbox (event_id, kind, payload) '
      'SELECT outbox_uuid7(), %L, outbox_data(%L, id) FROM %I ORDER BY created_at, id', t, t, t);
  END LOOP;
END $$"""


def upgrade() -> None:
    for table in BERHENTI:
        # outbox_jam stays: it only keeps updated_at, which the edge still reads
        op.execute(f"DROP TRIGGER outbox_tulis ON {table}")
    op.execute(_outbox_data(_branches(_v3())))
    op.execute(_isi_awal(KIRIM))
    kinds = ", ".join(f"'{t}'" for t in BERHENTI)
    op.execute(f"UPDATE outbox SET sent_at = now() WHERE sent_at IS NULL AND kind IN ({kinds})")


def downgrade() -> None:
    v3 = _v3()
    op.execute(_outbox_data(v3.BRANCHES))
    op.execute(_isi_awal(v3.KIRIM))
    for table in BERHENTI:
        op.execute(
            f"CREATE TRIGGER outbox_tulis AFTER INSERT OR UPDATE ON {table} "
            "FOR EACH ROW EXECUTE FUNCTION outbox_tulis()"
        )
    # rows marked sent by the upgrade stay sent: the cloud no longer stores them either way

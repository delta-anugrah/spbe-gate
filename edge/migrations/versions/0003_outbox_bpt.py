"""outbox in the bpt contract shape: seq, DB triggers on the nine contract tables, one-off fill

Revision ID: 0003
Revises: 0002
Create Date: 2026-11-14 18:00:00

Every write to the nine tables (web, edge, seed alike) adds one outbox row whose payload is the
contract's `data` (docs/SPEC-SYNC-BPT.md): display fields joined, excluded fields never selected,
decimals as text, UTC ISO times. `updated_at` is set by a BEFORE trigger to clock_timestamp().
"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0003"
down_revision: str | Sequence[str] | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# The contract order: parents before children, so the cloud finds the rows a child points at.
KIRIM = (
    "companies",
    "vehicles",
    "crews",
    "documents",
    "visits",
    "transactions",
    "overrides",
    "unloading_params",
    "qc_samplings",
)

COMMON = (
    "'id', x.id, 'created_at', outbox_waktu(x.created_at), "
    "'updated_at', outbox_waktu(x.updated_at), 'deleted_at', outbox_waktu(x.deleted_at)"
)

# One SELECT per table; its keys are contract §4 (an excluded key is simply never selected).
BRANCHES = {
    "visits": f"""
      SELECT jsonb_build_object({COMMON},
        'site_id', x.site_id, 'flow', x.flow, 'vehicle_id', x.vehicle_id, 'crew_id', x.crew_id,
        'document_id', x.document_id, 'in_attempt_id', x.in_attempt_id,
        'out_attempt_id', x.out_attempt_id, 'gate_in_at', outbox_waktu(x.gate_in_at),
        'gate_out_at', outbox_waktu(x.gate_out_at), 'state', x.state, 'flags', to_jsonb(x.flags),
        'plate', v.plate_display, 'vehicle_type', v.type, 'company_code', c.code,
        'company_name', c.name, 'document_type', dk.type, 'document_number', dk.number,
        'crew_code', cr.code)
      INTO res FROM visits x
        LEFT JOIN vehicles v ON v.id = x.vehicle_id
        LEFT JOIN companies c ON c.id = v.company_id
        LEFT JOIN documents dk ON dk.id = x.document_id
        LEFT JOIN crews cr ON cr.id = x.crew_id
      WHERE x.id = $2""",
    "transactions": f"""
      SELECT jsonb_build_object({COMMON},
        'visit_id', x.visit_id, 'kind', x.kind, 'document_id', x.document_id,
        'qty', x.qty::text, 'uom', x.uom, 'qty_document', x.qty_document::text,
        'variance', x.variance::text, 'posted_to_erp_at', outbox_waktu(x.posted_to_erp_at),
        'erp_ref', x.erp_ref, 'plate', v.plate_display, 'document_number', dk.number)
      INTO res FROM transactions x
        LEFT JOIN visits vi ON vi.id = x.visit_id
        LEFT JOIN vehicles v ON v.id = vi.vehicle_id
        LEFT JOIN documents dk ON dk.id = x.document_id
      WHERE x.id = $2""",
    "overrides": f"""
      SELECT jsonb_build_object({COMMON},
        'attempt_id', x.attempt_id, 'user_id', x.user_id, 'hold_code', x.hold_code,
        'action', x.action, 'reason', x.reason, 'lane_code', l.code, 'plate', v.plate_display,
        'user_code', u.code)
      INTO res FROM overrides x
        LEFT JOIN attempts a ON a.id = x.attempt_id
        LEFT JOIN lanes l ON l.id = a.lane_id
        LEFT JOIN vehicles v ON v.id = a.vehicle_id
        LEFT JOIN users u ON u.id = x.user_id
      WHERE x.id = $2""",
    "unloading_params": f"""
      SELECT jsonb_build_object({COMMON},
        'visit_id', x.visit_id, 'phase', x.phase, 'level_pct', x.level_pct,
        'pressure_kgcm2', x.pressure_kgcm2, 'temp_c', x.temp_c, 'source', x.source,
        'ts', outbox_waktu(x.ts), 'user_id', x.user_id, 'user_code', u.code)
      INTO res FROM unloading_params x LEFT JOIN users u ON u.id = x.user_id
      WHERE x.id = $2""",
    "qc_samplings": f"""
      SELECT jsonb_build_object({COMMON},
        'visit_id', x.visit_id,
        'samples', (SELECT jsonb_agg(jsonb_build_object(
            'weight_kg', (e.v->>'weight_kg')::float8, 'leak_ok', (e.v->>'leak_ok')::boolean)
            ORDER BY e.n)
          FROM jsonb_array_elements(x.samples) WITH ORDINALITY AS e(v, n)),
        'user_id', x.user_id, 'user_code', u.code)
      INTO res FROM qc_samplings x LEFT JOIN users u ON u.id = x.user_id
      WHERE x.id = $2""",
    "vehicles": f"""
      SELECT jsonb_build_object({COMMON},
        'plate_display', x.plate_display, 'plate_key', x.plate_key, 'type', x.type,
        'company_id', x.company_id, 'capacity_kg', x.capacity_kg::text,
        'capacity_cylinders', x.capacity_cylinders,
        'kir_valid_until', to_char(x.kir_valid_until, 'YYYY-MM-DD'), 'status', x.status,
        'company_code', c.code, 'company_name', c.name)
      INTO res FROM vehicles x LEFT JOIN companies c ON c.id = x.company_id
      WHERE x.id = $2""",
    "companies": f"""
      SELECT jsonb_build_object({COMMON}, 'code', x.code, 'name', x.name, 'kind', x.kind)
      INTO res FROM companies x WHERE x.id = $2""",
    "documents": f"""
      SELECT jsonb_build_object({COMMON},
        'site_id', x.site_id, 'type', x.type, 'number', x.number, 'company_id', x.company_id,
        'vehicle_id', x.vehicle_id, 'qty', x.qty::text, 'uom', x.uom, 'product', x.product,
        'valid_from', outbox_waktu(x.valid_from), 'valid_to', outbox_waktu(x.valid_to),
        'status', x.status, 'erp_ref', x.erp_ref, 'company_code', c.code,
        'company_name', c.name, 'plate', v.plate_display)
      INTO res FROM documents x
        LEFT JOIN companies c ON c.id = x.company_id
        LEFT JOIN vehicles v ON v.id = x.vehicle_id
      WHERE x.id = $2""",
    "crews": f"""
      SELECT jsonb_build_object({COMMON},
        'code', x.code, 'role', x.role, 'company_id', x.company_id,
        'license_valid_until', to_char(x.license_valid_until, 'YYYY-MM-DD'),
        'status', x.status, 'consent_at', outbox_waktu(x.consent_at),
        'company_code', c.code, 'company_name', c.name)
      INTO res FROM crews x LEFT JOIN companies c ON c.id = x.company_id
      WHERE x.id = $2""",
}


def _outbox_data() -> str:
    cases = "\n".join(f"    WHEN '{kind}' THEN{sql};" for kind, sql in BRANCHES.items())
    return f"""
CREATE FUNCTION outbox_data(kind text, id uuid) RETURNS jsonb LANGUAGE plpgsql STABLE AS $$
DECLARE res jsonb;
BEGIN
  CASE $1
{cases}
    ELSE RAISE EXCEPTION 'outbox_data: %', $1;
  END CASE;
  RETURN res;
END $$"""


def upgrade() -> None:
    op.execute("ALTER TABLE outbox ADD COLUMN seq bigserial NOT NULL")
    op.execute("CREATE UNIQUE INDEX uq_outbox_seq ON outbox (seq)")
    op.execute("DROP INDEX ix_outbox_unsent")
    op.execute("CREATE INDEX ix_outbox_unsent ON outbox (seq) WHERE sent_at IS NULL")

    op.execute("""
CREATE FUNCTION outbox_uuid7() RETURNS uuid LANGUAGE sql VOLATILE AS $$
  SELECT encode(set_bit(set_bit(overlay(uuid_send(gen_random_uuid()) PLACING
    substring(int8send(floor(extract(epoch FROM clock_timestamp()) * 1000)::bigint) FROM 3)
    FROM 1 FOR 6), 52, 1), 53, 1), 'hex')::uuid $$""")
    op.execute("""
CREATE FUNCTION outbox_waktu(t timestamptz) RETURNS text LANGUAGE sql IMMUTABLE AS $$
  SELECT to_char(t AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.US"Z"') $$""")
    op.execute(_outbox_data())
    op.execute("""
CREATE FUNCTION outbox_jam() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN NEW.updated_at := clock_timestamp(); RETURN NEW; END $$""")
    op.execute("""
CREATE FUNCTION outbox_tulis() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  INSERT INTO outbox (event_id, kind, payload)
  VALUES (outbox_uuid7(), TG_TABLE_NAME, outbox_data(TG_TABLE_NAME, NEW.id));
  RETURN NULL;
END $$""")

    for table in KIRIM:
        op.execute(
            f"CREATE TRIGGER outbox_jam BEFORE INSERT OR UPDATE ON {table} "
            "FOR EACH ROW EXECUTE FUNCTION outbox_jam()"
        )
        op.execute(
            f"CREATE TRIGGER outbox_tulis AFTER INSERT OR UPDATE ON {table} "
            "FOR EACH ROW EXECUTE FUNCTION outbox_tulis()"
        )

    tables = ", ".join(f"'{t}'" for t in KIRIM)
    op.execute(f"""
CREATE FUNCTION outbox_isi_awal() RETURNS void LANGUAGE plpgsql AS $$
DECLARE t text;
BEGIN
  FOREACH t IN ARRAY ARRAY[{tables}] LOOP
    EXECUTE format('INSERT INTO outbox (event_id, kind, payload) '
      'SELECT outbox_uuid7(), %L, outbox_data(%L, id) FROM %I ORDER BY created_at, id', t, t, t);
  END LOOP;
END $$""")
    # Rows of the old shape and the edge-only kinds (attempts, gate_events, checklists) were never
    # sent and nothing reads them now; the nine tables are filled again below in the new shape.
    op.execute("UPDATE outbox SET sent_at = now() WHERE sent_at IS NULL")
    op.execute("SELECT outbox_isi_awal()")


def downgrade() -> None:
    for table in KIRIM:
        op.execute(f"DROP TRIGGER outbox_tulis ON {table}")
        op.execute(f"DROP TRIGGER outbox_jam ON {table}")
    for fn in ("outbox_tulis()", "outbox_jam()", "outbox_isi_awal()"):
        op.execute(f"DROP FUNCTION {fn}")
    op.execute("DROP FUNCTION outbox_data(text, uuid)")
    op.execute("DROP FUNCTION outbox_waktu(timestamptz)")
    op.execute("DROP FUNCTION outbox_uuid7()")
    op.execute("DROP INDEX ix_outbox_unsent")
    op.execute("ALTER TABLE outbox DROP COLUMN seq")
    op.execute("CREATE INDEX ix_outbox_unsent ON outbox (created_at) WHERE sent_at IS NULL")

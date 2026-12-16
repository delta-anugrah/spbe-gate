"""documents: origin, maker, conflict, number key; role actions; document edits; doc_check on

Revision ID: 0013
Revises: 0012
Create Date: 2026-12-15 22:00:00

SPA/LO are issued in the cloud and checked here (plan 2026-12-15-spa-lo-dari-cloud). A document
says where it came from (`source`), who made it and why (a gate-made one needs a reason of at
least 10 characters, the lanes override's rule), and whether the cloud has checked it. The number
is unique by `number_key` (type + the number with its spaces and case folded, bpt's
`normalise_number`) among live rows that are not in conflict, so a cloud copy and a gate copy of
one number can sit side by side until a person settles them. The outbox payload of a document
gains the new fields; it is built when the row is written (AFTER trigger), so every edit is its
own version.

Edited in place after its first commit (outbox_jam/outbox_tulis skip on `spbe.dari_awan`, the
stub-company skip in outbox_isi_awal, `documents.edited_id`): 0013 was never released and
not merged to dev before the 2026-12-17 field test, only applied on dev databases. Alembic never
re-runs an applied revision, so every database that already ran an earlier 0013 (dev databases,
the test VM pc-spbe-paket, test clusters) must be reset and migrated again; it would otherwise keep
the old triggers and columns.
"""

import importlib.util
from collections.abc import Sequence
from pathlib import Path
from types import ModuleType

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0013"
down_revision: str | Sequence[str] | None = "0012"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

REASON_MIN = 10  # lanes.py Override reason min_length
OLD_REASON = "Data sebelum SPA/LO cloud"
ACTIONS = ("buat_manual", "ubah", "batal")
# collapse whitespace first, then trim: btrim alone leaves a tab or newline at the edge
KEY = "type || ':' || upper(btrim(regexp_replace(number, '\\s+', ' ', 'g')))"
# kontrak-spbe-v1 section 4: seven optional keys, null left out; edited_by stays local
EXTRA = (
    ") || jsonb_strip_nulls(jsonb_build_object('source', x.source, "
    "'created_by_name', x.created_by_name, 'reason', x.reason, 'cloud_checked', x.cloud_checked, "
    "'edited_by_name', x.edited_by_name, 'edit_reason', x.edit_reason, "
    "'edited_at', outbox_waktu(x.edited_at), 'edit_id', x.edited_id))"
)
TAIL = "'plate', v.plate_display)\n      INTO res FROM documents x"


def _v4() -> ModuleType:
    """0004, whose branches and function builder this one reuses (one source per SELECT)."""
    path = Path(__file__).with_name("0004_outbox_lima_jenis.py")
    spec = importlib.util.spec_from_file_location("outbox_0004", path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _outbox_data(v4: ModuleType, *, new: bool) -> str:
    branches = v4._branches(v4._v3())
    if new:
        old = branches["documents"]
        assert TAIL in old, "0004's documents SELECT changed: update 0013"
        branches["documents"] = old.replace(TAIL, TAIL.replace(")\n", EXTRA + "\n", 1))
    return str(v4._outbox_data(branches))


# inbox_dokumen.py sets spbe.dari_awan = 'on': the cloud has those rows, so no stamp, no outbox row
SKIP = "IF current_setting('spbe.dari_awan', true) = 'on' THEN RETURN {ret}; END IF;\n  "


def _jam(*, skip: bool) -> str:
    guard = SKIP.format(ret="NEW") if skip else ""
    return (
        "CREATE OR REPLACE FUNCTION outbox_jam() RETURNS trigger LANGUAGE plpgsql AS $$\n"
        f"BEGIN {guard}NEW.updated_at := clock_timestamp(); RETURN NEW; END $$"
    )


def _tulis(*, skip: bool) -> str:
    guard = SKIP.format(ret="NULL") if skip else ""
    return (
        "CREATE OR REPLACE FUNCTION outbox_tulis() RETURNS trigger LANGUAGE plpgsql AS $$\n"
        f"BEGIN\n  {guard}INSERT INTO outbox (event_id, kind, payload)\n"
        "  VALUES (outbox_uuid7(), TG_TABLE_NAME, outbox_data(TG_TABLE_NAME, NEW.id));\n"
        "  RETURN NULL;\nEND $$"
    )


# the gate keeper makes a manual document; the supervisor also edits and cancels (controller ruling)
DEFAULTS = (("GATE_KEEPER", ("buat_manual",)), ("SITE_SUPERVISOR", ACTIONS))
GRANTED = "grants_0013"  # sync_state: the roles whose dokumen VIEW this migration gave
# names go up as created_by_name/edited_by_name; the cloud refuses these (teks-tidak-aman)
LINE_SEPS = "".join(rf"\u{c:04x}" for c in (0x2028, 0x2029))  # escapes, not raw
BAD = rf"[<>\u0001-\u001f\u007f-\u009f{LINE_SEPS}]"  # apostrophes and & stay: Ma'ruf is a name
CLEAN_NAMES = f"""
UPDATE users SET name = CASE
  WHEN char_length(btrim(regexp_replace(name, '{BAD}', '', 'g'))) >= 3
  THEN btrim(regexp_replace(name, '{BAD}', '', 'g')) ELSE code END
WHERE name ~ '{BAD}'"""


def _default_grants() -> None:
    """Dokumen VIEW where a role has no level (a set level stays), then the default actions."""
    conn = op.get_bind()
    roles = [r for r, _ in DEFAULTS]
    given = conn.execute(
        sa.text(
            "INSERT INTO role_permissions (role, feature, level) "
            "SELECT code, 'dokumen', 'VIEW' FROM roles WHERE code = ANY(:roles) "
            "ON CONFLICT DO NOTHING RETURNING role"
        ),
        {"roles": roles},
    ).scalars()
    conn.execute(
        sa.text("INSERT INTO sync_state (key, value) VALUES (:k, :v)"),
        {"k": GRANTED, "v": ",".join(sorted(given))},
    )
    for role, actions in DEFAULTS:
        for action in actions:
            conn.execute(
                sa.text(
                    "INSERT INTO role_actions (role, feature, action) "
                    "SELECT code, 'dokumen', :a FROM roles WHERE code = :r ON CONFLICT DO NOTHING"
                ),
                {"r": role, "a": action},
            )


def upgrade() -> None:
    op.execute(
        f"CREATE FUNCTION documents_number_key(type text, number text) RETURNS text "
        f"LANGUAGE sql IMMUTABLE AS $$ SELECT {KEY} $$"
    )
    # edited_id = the gate edit's document_edits id (edit_id); a write not setting it clears it
    op.execute("""
CREATE FUNCTION documents_key_trigger() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  NEW.number_key := documents_number_key(NEW.type, NEW.number);
  IF TG_OP = 'UPDATE' AND NEW.edited_id IS NOT DISTINCT FROM OLD.edited_id THEN
    NEW.edited_id := NULL;
  END IF;
  RETURN NEW;
END $$""")

    for col in (
        "source text NOT NULL DEFAULT 'GATE'",
        "created_by uuid",
        "created_by_name text",
        "reason text",
        "cloud_checked boolean NOT NULL DEFAULT false",
        "conflict boolean NOT NULL DEFAULT false",
        "number_key text",
        "edited_by uuid",
        "edited_by_name text",
        "edit_reason text",
        "edited_at timestamptz",
        "edited_id uuid",
    ):
        op.execute(f"ALTER TABLE documents ADD COLUMN {col}")
    # Backfill without queueing every old row again (the cloud has them) or bumping updated_at.
    op.execute("ALTER TABLE documents DISABLE TRIGGER USER")
    op.execute(
        f"UPDATE documents SET reason = '{OLD_REASON}', "
        "number_key = documents_number_key(type, number)"
    )
    # 'LO/1' and ' lo/1' both live: the oldest stays, the newer become conflicts (unique index)
    op.execute("""
UPDATE documents d SET conflict = true FROM (
  SELECT id, row_number() OVER (PARTITION BY number_key ORDER BY created_at, id) AS rn
  FROM documents WHERE deleted_at IS NULL AND status <> 'CANCELLED') r
WHERE d.id = r.id AND r.rn > 1""")
    op.execute("ALTER TABLE documents ENABLE TRIGGER USER")
    op.execute("ALTER TABLE documents ALTER COLUMN number_key SET NOT NULL")
    op.create_check_constraint(
        op.f("ck_documents_source"), "documents", "source IN ('CLOUD', 'GATE')"
    )
    op.create_check_constraint(
        op.f("ck_documents_gate_reason"),
        "documents",
        f"source <> 'GATE' OR (reason IS NOT NULL AND char_length(btrim(reason)) >= {REASON_MIN})",
    )
    op.execute(
        "CREATE TRIGGER documents_key BEFORE INSERT OR UPDATE ON documents "
        "FOR EACH ROW EXECUTE FUNCTION documents_key_trigger()"
    )
    op.drop_constraint(op.f("uq_documents_type_number"), "documents", type_="unique")
    op.execute(
        "CREATE UNIQUE INDEX uq_documents_number_key ON documents (number_key) "
        "WHERE NOT conflict AND deleted_at IS NULL AND status <> 'CANCELLED'"
    )
    op.execute(_outbox_data(_v4(), new=True))
    op.execute(_jam(skip=True))
    op.execute(_tulis(skip=True))
    # a pulled document's stub company (created_at = STUB_AT) stays down; quotes doubled in SQL
    skip_stub = "FROM %I WHERE created_at <> ''2000-01-01T00:00:00Z'' ORDER BY"
    op.execute(_v4()._isi_awal(_v4().KIRIM).replace("FROM %I ORDER BY", skip_stub))

    op.create_table(
        "role_actions",
        sa.Column("role", sa.Text(), nullable=False),
        sa.Column("feature", sa.Text(), nullable=False),
        sa.Column("action", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(
            ["role"], ["roles.code"], name=op.f("fk_role_actions_role_roles"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("role", "feature", "action", name=op.f("pk_role_actions")),
    )
    for action in ACTIONS:
        op.execute(
            "INSERT INTO role_actions (role, feature, action) "
            f"SELECT role, feature, '{action}' FROM role_permissions "
            "WHERE feature = 'dokumen' AND level = 'EDIT'"
        )
    _default_grants()
    op.execute(CLEAN_NAMES)

    op.create_table(
        "document_edits",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("document_id", sa.Uuid(), nullable=False),
        sa.Column(
            "at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column("by_staff", sa.Uuid(), nullable=True),
        sa.Column("by_name", sa.Text(), nullable=False),
        sa.Column("origin", sa.Text(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("changes", postgresql.JSONB(), server_default=sa.text("'{}'"), nullable=False),
        sa.CheckConstraint("origin IN ('CLOUD', 'GATE')", name=op.f("ck_document_edits_origin")),
        sa.ForeignKeyConstraint(
            ["document_id"], ["documents.id"], name=op.f("fk_document_edits_document_id_documents")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_document_edits")),
    )
    op.create_index(op.f("ix_document_edits_document_id"), "document_edits", ["document_id", "at"])

    op.execute(
        "INSERT INTO sync_state (key, value) VALUES ('docs_cursor', ''), ('docs_pulled_at', '') "
        "ON CONFLICT (key) DO NOTHING"
    )
    op.execute(
        "INSERT INTO gate_settings (key, enabled) VALUES ('doc_check', true) "
        "ON CONFLICT (key) DO NOTHING"
    )


def downgrade() -> None:
    op.execute("DELETE FROM gate_settings WHERE key = 'doc_check' AND updated_by IS NULL")
    # only a VIEW this migration gave, still VIEW; staff names stay cleaned (nothing to restore)
    op.execute(
        "DELETE FROM role_permissions WHERE feature = 'dokumen' AND level = 'VIEW' AND role = ANY("
        f"string_to_array((SELECT value FROM sync_state WHERE key = '{GRANTED}'), ','))"
    )
    op.execute(
        f"DELETE FROM sync_state WHERE key IN ('docs_cursor', 'docs_pulled_at', '{GRANTED}')"
    )
    op.drop_table("document_edits")
    op.drop_table("role_actions")
    op.execute(_outbox_data(_v4(), new=False))
    op.execute(_jam(skip=False))
    op.execute(_tulis(skip=False))
    op.execute(_v4()._isi_awal(_v4().KIRIM))
    op.execute("DROP INDEX uq_documents_number_key")
    op.execute("DROP TRIGGER documents_key ON documents")
    op.drop_constraint(op.f("ck_documents_gate_reason"), "documents", type_="check")
    op.drop_constraint(op.f("ck_documents_source"), "documents", type_="check")
    for col in (
        "edited_id",
        "edited_at",
        "edit_reason",
        "edited_by_name",
        "edited_by",
        "number_key",
        "conflict",
        "cloud_checked",
        "reason",
        "created_by_name",
        "created_by",
        "source",
    ):
        op.execute(f"ALTER TABLE documents DROP COLUMN {col}")
    # fails if two live rows now share (type, number): settle the conflict first
    op.create_unique_constraint(op.f("uq_documents_type_number"), "documents", ["type", "number"])
    op.execute("DROP FUNCTION documents_key_trigger()")
    op.execute("DROP FUNCTION documents_number_key(text, text)")

"""gate flow from SOP-OPS-002: roles, extra roles, SOP switches, visit SOP fields, nonconformities

Revision ID: 0016
Revises: 0015
Create Date: 2026-12-17 02:00:00

Spec: bpt docs/superpowers/specs/2026-12-17-alur-gate-sop-design.md, sections 2, 3 and 5.

- roles KEPALA_REGU (KR) and PETUGAS_ADMINISTRASI (PA), both with gate VIEW (they act on the gate
  keeper's tablet with their own code + PIN); SITE_SUPERVISOR is shown as "Manager SPBE" (code and
  SPV prefix kept: issued staff codes stay valid). A name a Developer changed is kept.
- users.extra_roles: roles held besides users.role, for the PIN actions only (one person, several
  roles); limited to the four SOP roles.
- gate_settings keys: manager_hold, facility_check, crew_check, sop_exit, gi_cloud (all off: no
  row), and facility_ready (the Manager's facility switch, a state, not a Developer switch).
- vehicles.type and visits.flow take OWNER (an SPBE's own vehicle: RFID only). Owner vehicles come
  from the cloud masters; the tablet does not make them.
- visits: BAST, Kepala Regu verification, counted cylinders and Good Issue (names as the cloud
  contract's optional visit keys). Not sent to the cloud by this migration (outbox_data unchanged).
- nonconformities (Ketidaksesuaian): one row per HOLD, its decision filled by the override.
Not contract tables: no outbox trigger.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0016"
down_revision: str | Sequence[str] | None = "0015"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OLD_KEYS = (
    "'doc_check', 'cargo_check', 'exit_check', 'kir_check', 'live_gate', 'tag_check', "
    "'voice_rfid', 'voice_plate', 'voice_doc', 'voice_face', 'voice_gate'"
)
SOP_KEYS = (
    "manager_hold",
    "facility_check",
    "crew_check",
    "sop_exit",
    "gi_cloud",
    "facility_ready",
)
NEW_KEYS = OLD_KEYS + "".join(f", '{k}'" for k in SOP_KEYS)
SOP_ROLES = "'GATE_KEEPER', 'KEPALA_REGU', 'SITE_SUPERVISOR', 'PETUGAS_ADMINISTRASI'"
ROLES = (
    ("KEPALA_REGU", "Kepala Regu", ("KR", "KRG", "KR2")),
    ("PETUGAS_ADMINISTRASI", "Petugas Administrasi", ("PA", "PADM", "PA2")),
)
NAME = sa.Text()
WHO = sa.Uuid()
WHEN = sa.DateTime(timezone=True)
VISIT_COLUMNS = (
    ("bast_number", NAME),
    ("bast_at", WHEN),  # unloading finished, as on the BAST
    ("bast_kg", sa.Numeric(14, 3)),
    ("bast_signers", NAME),  # manual form: who signed it
    ("bast_photo", NAME),  # the photo's path under the data dir; null: the manual form
    ("bast_manual", sa.Boolean()),
    ("bast_reason", NAME),  # manual form: why there is no photo
    ("bast_by", WHO),
    ("bast_by_name", NAME),  # "PA-001 Nama", as every *_by_name
    ("bast_recorded_at", WHEN),
    ("verified_by", WHO),
    ("verified_by_name", NAME),
    ("verified_at", WHEN),
    ("cylinders_out", sa.Integer()),
    ("counted_by_name", NAME),
    ("counted_at", WHEN),
    ("gi_number", NAME),  # from the cloud; null while queued
    ("gi_state", NAME),  # PENDING (asking the cloud) | POSTED | QUEUED (manual mode: sent later)
    ("gi_by_name", NAME),
    ("gi_at", WHEN),
)


def _swap_check(table: str, name: str, sql: str) -> None:
    op.drop_constraint(op.f(name), table, type_="check")
    op.create_check_constraint(op.f(name), table, sql)


def upgrade() -> None:
    conn = op.get_bind()
    for code, name, prefixes in ROLES:
        if conn.execute(sa.text("SELECT 1 FROM roles WHERE code = :c"), {"c": code}).first():
            continue
        # a prefix or name a role made on the tablet already took: the next free one
        taken = {r[0] for r in conn.execute(sa.text("SELECT code_prefix FROM roles"))}
        prefix = next((p for p in prefixes if p not in taken), None)
        if prefix is None:  # every fallback taken: the Developer acts for it (server/sop.ts)
            continue
        named = conn.execute(
            sa.text("SELECT 1 FROM roles WHERE lower(name) = lower(:n)"), {"n": name}
        ).first()
        conn.execute(
            sa.text(
                "INSERT INTO roles (code, name, built_in, code_prefix) VALUES (:c, :n, true, :p)"
            ),
            {"c": code, "n": f"{name} (SOP)" if named else name, "p": prefix},
        )
    op.execute(
        "INSERT INTO role_permissions (role, feature, level) SELECT code, 'gate', 'VIEW' "
        "FROM roles WHERE code IN ('KEPALA_REGU', 'PETUGAS_ADMINISTRASI') ON CONFLICT DO NOTHING"
    )
    op.execute(
        "UPDATE roles SET name = 'Manager SPBE' WHERE code = 'SITE_SUPERVISOR' "
        "AND name = 'Supervisor'"
    )
    op.add_column(
        "users",
        sa.Column("extra_roles", sa.ARRAY(sa.Text()), server_default="{}", nullable=False),
    )
    op.create_check_constraint(
        op.f("ck_users_extra_roles"), "users", f"extra_roles <@ ARRAY[{SOP_ROLES}]::text[]"
    )
    _swap_check("gate_settings", "ck_gate_settings_key", f"key IN ({NEW_KEYS})")
    _swap_check("vehicles", "ck_vehicles_type", "type IN ('SKID_TANK', 'AGENT_TRUCK', 'OWNER')")
    _swap_check("visits", "ck_visits_flow", "flow IN ('RECEIVING', 'DISPATCH', 'OWNER')")
    for name, type_ in VISIT_COLUMNS:
        op.add_column("visits", sa.Column(name, type_, nullable=True))
    op.create_check_constraint(
        op.f("ck_visits_gi_state"),
        "visits",
        "gi_state IS NULL OR gi_state IN ('PENDING', 'POSTED', 'QUEUED')",
    )
    op.create_table(
        "nonconformities",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("attempt_id", sa.Uuid(), nullable=False),
        sa.Column("visit_id", sa.Uuid(), nullable=True),
        sa.Column("lane_id", sa.Uuid(), nullable=False),
        sa.Column("gate", sa.Text(), nullable=False),
        sa.Column("vehicle_id", sa.Uuid(), nullable=True),
        sa.Column("check_code", sa.Text(), nullable=False),
        sa.Column("reported_to", sa.Text(), nullable=True),
        sa.Column("decision", sa.Text(), nullable=True),
        sa.Column("decided_by", sa.Uuid(), nullable=True),
        sa.Column("decided_by_code", sa.Text(), nullable=True),
        sa.Column("decided_by_name", sa.Text(), nullable=True),
        sa.Column("decided_at", WHEN, nullable=True),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("created_at", WHEN, server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", WHEN, server_default=sa.text("now()"), nullable=False),
        sa.Column("deleted_at", WHEN, nullable=True),
        sa.CheckConstraint("gate IN ('IN', 'OUT')", name=op.f("ck_nonconformities_gate")),
        sa.CheckConstraint(
            "decision IN ('ALLOW', 'REJECT')", name=op.f("ck_nonconformities_decision")
        ),
        sa.ForeignKeyConstraint(
            ["attempt_id"], ["attempts.id"], name=op.f("fk_nonconformities_attempt_id_attempts")
        ),
        sa.ForeignKeyConstraint(
            ["visit_id"], ["visits.id"], name=op.f("fk_nonconformities_visit_id_visits")
        ),
        sa.ForeignKeyConstraint(
            ["lane_id"], ["lanes.id"], name=op.f("fk_nonconformities_lane_id_lanes")
        ),
        sa.ForeignKeyConstraint(
            ["vehicle_id"], ["vehicles.id"], name=op.f("fk_nonconformities_vehicle_id_vehicles")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_nonconformities")),
    )
    op.create_index("ix_nonconformities_attempt", "nonconformities", ["attempt_id", "created_at"])


def downgrade() -> None:
    op.drop_index("ix_nonconformities_attempt", table_name="nonconformities")
    op.drop_table("nonconformities")
    op.drop_constraint(op.f("ck_visits_gi_state"), "visits", type_="check")
    for name, _ in VISIT_COLUMNS:
        op.drop_column("visits", name)
    keys = ", ".join(f"'{k}'" for k in SOP_KEYS)
    op.execute(f"DELETE FROM gate_settings WHERE key IN ({keys})")
    _swap_check("gate_settings", "ck_gate_settings_key", f"key IN ({OLD_KEYS})")
    # an OWNER row stops the downgrade here rather than being dropped
    _swap_check("vehicles", "ck_vehicles_type", "type IN ('SKID_TANK', 'AGENT_TRUCK')")
    _swap_check("visits", "ck_visits_flow", "flow IN ('RECEIVING', 'DISPATCH')")
    op.drop_constraint(op.f("ck_users_extra_roles"), "users", type_="check")
    op.drop_column("users", "extra_roles")
    op.execute(
        "UPDATE roles SET name = 'Supervisor' WHERE code = 'SITE_SUPERVISOR' "
        "AND name = 'Manager SPBE'"
    )
    op.execute("DELETE FROM role_permissions WHERE role IN ('KEPALA_REGU', 'PETUGAS_ADMINISTRASI')")
    op.execute(
        "DELETE FROM roles WHERE code IN ('KEPALA_REGU', 'PETUGAS_ADMINISTRASI') "
        "AND NOT EXISTS (SELECT 1 FROM users u WHERE u.role = roles.code)"
    )

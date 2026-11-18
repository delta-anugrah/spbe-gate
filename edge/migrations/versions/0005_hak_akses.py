"""hak akses: roles, role_permissions, audit_akses; users.role becomes a FK to roles.code

Revision ID: 0005
Revises: 0004
Create Date: 2026-11-18 12:00:00

Per-role access moves from code to Postgres (spec 2026-11-18-hak-akses-dan-aktivasi-pc, 5.1).
The three built-in roles are seeded to match today's behaviour. DEVELOPER has no permission
rows: its rights stay in code. ADMIN, HQ and REGION are not carried over; a user still on one
of them stops the upgrade.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0005"
down_revision: str | Sequence[str] | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ROLES = (
    ("DEVELOPER", "Developer", "DEV"),
    ("SITE_SUPERVISOR", "Supervisor", "SPV"),
    ("GATE_KEEPER", "Petugas Gate", "GK"),
)
# copy of apps/web/src/lib/features.ts (Task 2); migrations never import app code
FEATURES = (
    "gate gate-langsung proses logbook skid-tank truk-agen uji-wajah daftar-wajah plat "
    "perusahaan kendaraan dokumen petugas hak-akses peran aktivasi-pc"
).split()
DEVELOPER_ONLY = {"hak-akses", "peran", "aktivasi-pc"}
GATE_KEEPER = {
    "gate": "EDIT",
    "gate-langsung": "EDIT",
    "proses": "EDIT",
    "logbook": "VIEW",
    "uji-wajah": "EDIT",
    "plat": "EDIT",
}  # the gate reads the vehicles it shows through its own feature (features.ts), not kendaraan
OLD_ROLES = "role IN ('ADMIN', 'HQ', 'REGION', 'SITE_SUPERVISOR', 'GATE_KEEPER')"


def upgrade() -> None:
    gone = (
        op.get_bind()
        .execute(
            sa.text(
                "SELECT code, role FROM users WHERE role IN ('ADMIN', 'HQ', 'REGION') ORDER BY code"
            )
        )
        .all()
    )
    if gone:
        listed = ", ".join(f"{r.code} ({r.role})" for r in gone)
        raise RuntimeError(
            f"Migration 0005 stopped, nothing changed: users still on a retired role: {listed}. "
            "Move them to SITE_SUPERVISOR or GATE_KEEPER, then upgrade again."
        )

    roles = op.create_table(
        "roles",
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("built_in", sa.Boolean(), nullable=False),
        sa.Column("code_prefix", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("code", name=op.f("pk_roles")),
        sa.UniqueConstraint("code_prefix", name=op.f("uq_roles_code_prefix")),
    )
    op.bulk_insert(
        roles, [{"code": c, "name": n, "built_in": True, "code_prefix": p} for c, n, p in ROLES]
    )

    perms = op.create_table(
        "role_permissions",
        sa.Column("role", sa.Text(), nullable=False),
        sa.Column("feature", sa.Text(), nullable=False),
        sa.Column("level", sa.Text(), nullable=False),
        sa.CheckConstraint("level IN ('VIEW', 'EDIT')", name=op.f("ck_role_permissions_level")),
        sa.ForeignKeyConstraint(
            ["role"],
            ["roles.code"],
            name=op.f("fk_role_permissions_role_roles"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("role", "feature", name=op.f("pk_role_permissions")),
    )
    supervisor = {f: "EDIT" for f in FEATURES if f not in DEVELOPER_ONLY}
    op.bulk_insert(
        perms,
        [
            {"role": role, "feature": f, "level": level}
            for role, grants in (("SITE_SUPERVISOR", supervisor), ("GATE_KEEPER", GATE_KEEPER))
            for f, level in grants.items()
        ],
    )

    op.create_table(
        "audit_akses",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column("by", sa.Uuid(), nullable=True),
        sa.Column("action", sa.Text(), nullable=False),
        sa.Column("detail", postgresql.JSONB(), server_default=sa.text("'{}'"), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_audit_akses")),
    )

    op.drop_constraint(op.f("ck_users_role"), "users", type_="check")
    op.create_foreign_key(op.f("fk_users_role_roles"), "users", "roles", ["role"], ["code"])


def downgrade() -> None:
    op.drop_constraint(op.f("fk_users_role_roles"), "users", type_="foreignkey")
    op.create_check_constraint(op.f("ck_users_role"), "users", OLD_ROLES)
    op.drop_table("audit_akses")
    op.drop_table("role_permissions")
    op.drop_table("roles")

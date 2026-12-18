"""two roles: GATE_KEEPER and DEVELOPER; the Supervisor, Kepala Regu and Petugas Administrasi go

Revision ID: 0022
Revises: 0021
Create Date: 2026-12-18 00:30:00

One gate keeper runs the whole gate in the field (Abel 2026-12-17). Every account on
SITE_SUPERVISOR, KEPALA_REGU or PETUGAS_ADMINISTRASI becomes GATE_KEEPER (its code stays valid),
extra roles are cleared, and GATE_KEEPER gets every feature the Supervisor held at its level,
except dokumen, which it keeps at VIEW (with its own buat_manual from 0013, not the
Supervisor's ubah and batal). The three roles are deleted; a role a
Developer made on the tablet stays. manager_hold is switched off: the SOP steps record the signed-in
gate keeper, no second code and PIN. Downgrade brings the three roles back with their 0016 rights;
the accounts and the gate keeper's wider rights stay (who was which is not kept).
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0022"
down_revision: str | Sequence[str] | None = "0021"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

GONE = "('SITE_SUPERVISOR', 'KEPALA_REGU', 'PETUGAS_ADMINISTRASI')"
# copy of 0005's lists; migrations never import app code
FEATURES = (
    "gate gate-langsung proses logbook skid-tank truk-agen uji-wajah daftar-wajah plat "
    "perusahaan kendaraan dokumen petugas"
).split()
OLD_ROLES = (
    ("SITE_SUPERVISOR", "Manager SPBE", "SPV"),
    ("KEPALA_REGU", "Kepala Regu", "KR"),
    ("PETUGAS_ADMINISTRASI", "Petugas Administrasi", "PA"),
)


def upgrade() -> None:
    # EDIT beats VIEW: the higher of the gate keeper's own level and the Supervisor's
    op.execute(
        "INSERT INTO role_permissions (role, feature, level) "
        "SELECT 'GATE_KEEPER', feature, level FROM role_permissions "
        "WHERE role = 'SITE_SUPERVISOR' "
        "ON CONFLICT (role, feature) DO UPDATE SET level = 'EDIT' WHERE EXCLUDED.level = 'EDIT'"
    )
    op.execute(
        "INSERT INTO role_permissions (role, feature, level) VALUES ('GATE_KEEPER', 'dokumen', "
        "'VIEW') ON CONFLICT (role, feature) DO UPDATE SET level = 'VIEW'"
    )
    op.execute(f"UPDATE users SET role = 'GATE_KEEPER', updated_at = now() WHERE role IN {GONE}")
    op.execute("UPDATE users SET extra_roles = '{}' WHERE extra_roles <> '{}'")
    op.execute(f"DELETE FROM roles WHERE code IN {GONE}")  # cascades their rights
    op.execute("DELETE FROM gate_settings WHERE key = 'manager_hold'")


def downgrade() -> None:
    conn = op.get_bind()
    taken = {r[0] for r in conn.execute(sa.text("SELECT code_prefix FROM roles"))}
    for code, name, prefix in OLD_ROLES:
        if prefix in taken:  # a role made since took the prefix: that role stays gone
            continue
        conn.execute(
            sa.text(
                "INSERT INTO roles (code, name, built_in, code_prefix) "
                "VALUES (:c, :n, true, :p) ON CONFLICT DO NOTHING"
            ),
            {"c": code, "n": name, "p": prefix},
        )
    conn.execute(
        sa.text(
            "INSERT INTO role_permissions (role, feature, level) "
            "SELECT 'SITE_SUPERVISOR', f, 'EDIT' FROM unnest(CAST(:f AS text[])) f "
            "WHERE EXISTS (SELECT 1 FROM roles WHERE code = 'SITE_SUPERVISOR') "
            "ON CONFLICT DO NOTHING"
        ),
        {"f": FEATURES},
    )
    op.execute(
        "INSERT INTO role_permissions (role, feature, level) SELECT code, 'gate', 'VIEW' "
        "FROM roles WHERE code IN ('KEPALA_REGU', 'PETUGAS_ADMINISTRASI') ON CONFLICT DO NOTHING"
    )

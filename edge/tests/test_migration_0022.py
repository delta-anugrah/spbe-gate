"""Migration 0022: two roles, the Supervisor's rights to the gate keeper (dokumen view only)."""

import asyncio

from alembic import command
from conftest import _admin
from test_migration_0004 import _sql
from test_migration_0013 import _db

USER = (
    "INSERT INTO users (id, code, name, role, pin_hash, extra_roles) "
    "VALUES (gen_random_uuid(), :c, :c, :r, 'x', :x)"
)
LEVELS = "SELECT feature, level FROM role_permissions WHERE role = :r"


def test_0022_two_roles() -> None:
    server, name, url, cfg = _db()
    try:
        command.upgrade(cfg, "0021")
        for code, role, extra in (
            ("SPV-001", "SITE_SUPERVISOR", []),
            ("KR-001", "KEPALA_REGU", []),
            ("PA-001", "PETUGAS_ADMINISTRASI", []),
            ("GK-001", "GATE_KEEPER", ["SITE_SUPERVISOR"]),
            ("DEV-001", "DEVELOPER", []),
        ):
            asyncio.run(_sql(url, USER, {"c": code, "r": role, "x": extra}))
        asyncio.run(
            _sql(url, "INSERT INTO gate_settings (key, enabled) VALUES ('manager_hold', true)")
        )
        spv = dict(asyncio.run(_sql(url, LEVELS, {"r": "SITE_SUPERVISOR"})))

        command.upgrade(cfg, "0022")
        users = dict(asyncio.run(_sql(url, "SELECT code, role FROM users")))
        assert users == {
            "SPV-001": "GATE_KEEPER",
            "KR-001": "GATE_KEEPER",
            "PA-001": "GATE_KEEPER",
            "GK-001": "GATE_KEEPER",
            "DEV-001": "DEVELOPER",
        }
        extra = asyncio.run(_sql(url, "SELECT 1 FROM users WHERE extra_roles <> '{}'"))
        assert extra == []
        roles = {r.code for r in asyncio.run(_sql(url, "SELECT code FROM roles"))}
        assert roles == {"DEVELOPER", "GATE_KEEPER"}
        gk = dict(asyncio.run(_sql(url, LEVELS, {"r": "GATE_KEEPER"})))
        assert gk == {**spv, "dokumen": "VIEW"}
        assert "peran" not in gk and "hak-akses" not in gk and "aktivasi-pc" not in gk
        actions = "SELECT action FROM role_actions WHERE role = 'GATE_KEEPER'"
        assert [r.action for r in asyncio.run(_sql(url, actions))] == ["buat_manual"]
        hold = "SELECT 1 FROM gate_settings WHERE key = 'manager_hold'"
        assert asyncio.run(_sql(url, hold)) == []

        command.downgrade(cfg, "0021")
        roles = {r.code for r in asyncio.run(_sql(url, "SELECT code FROM roles"))}
        assert {"SITE_SUPERVISOR", "KEPALA_REGU", "PETUGAS_ADMINISTRASI"} <= roles
        assert dict(asyncio.run(_sql(url, LEVELS, {"r": "KEPALA_REGU"}))) == {"gate": "VIEW"}
    finally:
        asyncio.run(_admin(server, f'DROP DATABASE "{name}" WITH (FORCE)'))

"""Migration 0032: the gate keeper edits documents (ubah), still never cancels; downgrade keeps a
hand-ticked ubah."""

import asyncio

from alembic import command
from conftest import _admin
from test_migration_0004 import _sql
from test_migration_0013 import _db

ACTIONS = (
    "SELECT action FROM role_actions "
    "WHERE role = 'GATE_KEEPER' AND feature = 'dokumen' ORDER BY action"
)
TICK = "INSERT INTO role_actions (role, feature, action) VALUES ('GATE_KEEPER', 'dokumen', 'ubah')"


def _actions(url: str) -> list[str]:
    return [r.action for r in asyncio.run(_sql(url, ACTIONS))]


def test_0032_gate_keeper_ubah() -> None:
    server, name, url, cfg = _db()
    try:
        command.upgrade(cfg, "0032")
        assert _actions(url) == ["buat_manual", "ubah"]
        command.downgrade(cfg, "0031")
        assert _actions(url) == ["buat_manual"]

        asyncio.run(_sql(url, TICK))  # a Developer ticked it before the upgrade
        command.upgrade(cfg, "0032")
        command.downgrade(cfg, "0031")
        assert _actions(url) == ["buat_manual", "ubah"]
    finally:
        asyncio.run(_admin(server, f'DROP DATABASE "{name}" WITH (FORCE)'))

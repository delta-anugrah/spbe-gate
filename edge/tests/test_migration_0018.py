"""Migration 0018: exit_plate_check is a key (no row: off), other keys stay, downgrade is clean."""

import asyncio

import pytest
from alembic import command
from conftest import _admin
from sqlalchemy.exc import DBAPIError
from test_migration_0004 import _sql
from test_migration_0013 import _db

KEY = "exit_plate_check"
ROW = "SELECT enabled FROM gate_settings WHERE key = :k"
INSERT = "INSERT INTO gate_settings (key, enabled) VALUES (:k, :e)"


def test_0018_exit_plate_check() -> None:
    server, name, url, cfg = _db()
    try:
        command.upgrade(cfg, "0017")
        with pytest.raises(DBAPIError):  # not a key yet
            asyncio.run(_sql(url, INSERT, {"k": KEY, "e": True}))

        command.upgrade(cfg, "0018")
        assert list(asyncio.run(_sql(url, ROW, {"k": KEY}))) == []  # no row: off
        asyncio.run(_sql(url, INSERT, {"k": KEY, "e": True}))
        with pytest.raises(DBAPIError):
            asyncio.run(_sql(url, INSERT, {"k": "plate_x", "e": True}))

        command.downgrade(cfg, "0017")
        assert list(asyncio.run(_sql(url, ROW, {"k": KEY}))) == []  # the row goes
        left = {r.key for r in asyncio.run(_sql(url, "SELECT key FROM gate_settings"))}
        assert {"voice_apd", "tag_check"} <= left  # the 0017 keys stay
        with pytest.raises(DBAPIError):  # the 0017 constraint is back
            asyncio.run(_sql(url, INSERT, {"k": KEY, "e": True}))
    finally:
        asyncio.run(_admin(server, f'DROP DATABASE "{name}" WITH (FORCE)'))

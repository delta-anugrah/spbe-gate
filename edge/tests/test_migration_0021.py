"""Migration 0021: voice_plate_spell is a key (no row: off), other keys stay, downgrade is clean."""

import asyncio

import pytest
from alembic import command
from conftest import _admin
from sqlalchemy.exc import DBAPIError
from test_migration_0004 import _sql
from test_migration_0013 import _db

KEY = "voice_plate_spell"
ROW = "SELECT enabled FROM gate_settings WHERE key = :k"
INSERT = "INSERT INTO gate_settings (key, enabled) VALUES (:k, :e)"


def test_0021_voice_plate_spell() -> None:
    server, name, url, cfg = _db()
    try:
        command.upgrade(cfg, "0020")
        with pytest.raises(DBAPIError):  # not a key yet
            asyncio.run(_sql(url, INSERT, {"k": KEY, "e": True}))

        command.upgrade(cfg, "0021")
        assert list(asyncio.run(_sql(url, ROW, {"k": KEY}))) == []  # no row: off
        asyncio.run(_sql(url, INSERT, {"k": KEY, "e": True}))
        asyncio.run(_sql(url, INSERT, {"k": "exit_plate_check", "e": True}))  # 0018's key stays
        with pytest.raises(DBAPIError):
            asyncio.run(_sql(url, INSERT, {"k": "voice_x", "e": True}))

        command.downgrade(cfg, "0020")
        assert list(asyncio.run(_sql(url, ROW, {"k": KEY}))) == []  # the row goes
        left = {r.key for r in asyncio.run(_sql(url, "SELECT key FROM gate_settings"))}
        assert {"voice_apd", "exit_plate_check"} <= left  # the 0018 keys stay
        with pytest.raises(DBAPIError):  # the 0018 constraint is back
            asyncio.run(_sql(url, INSERT, {"k": KEY, "e": True}))
    finally:
        asyncio.run(_admin(server, f'DROP DATABASE "{name}" WITH (FORCE)'))

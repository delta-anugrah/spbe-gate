"""Migration 0017: voice_apd and voice_facility start on, other keys stay, downgrade is clean."""

import asyncio

import pytest
from alembic import command
from conftest import _admin
from sqlalchemy.exc import DBAPIError
from test_migration_0004 import _sql
from test_migration_0013 import _db

NEW = ("voice_apd", "voice_facility")
OLD_VOICE = ("voice_rfid", "voice_plate", "voice_doc", "voice_face", "voice_gate")
ROWS = "SELECT key, enabled FROM gate_settings WHERE key LIKE 'voice\\_%' ORDER BY key"
INSERT = "INSERT INTO gate_settings (key, enabled) VALUES (:k, :e)"


def voice(url: str) -> dict[str, bool]:
    return {r.key: r.enabled for r in asyncio.run(_sql(url, ROWS))}


def test_0017_apd_and_facility_switches() -> None:
    server, name, url, cfg = _db()
    try:
        command.upgrade(cfg, "0016")
        assert set(voice(url)) == set(OLD_VOICE)
        asyncio.run(_sql(url, "UPDATE gate_settings SET enabled = false WHERE key = 'voice_rfid'"))
        asyncio.run(_sql(url, INSERT, {"k": "facility_ready", "e": True}))  # a 0016 key

        command.upgrade(cfg, "0017")
        assert voice(url) == {k: k != "voice_rfid" for k in (*OLD_VOICE, *NEW)}  # saved ones kept
        with pytest.raises(DBAPIError):
            asyncio.run(_sql(url, INSERT, {"k": "voice_x", "e": True}))

        asyncio.run(_sql(url, "UPDATE gate_settings SET enabled = false WHERE key = 'voice_apd'"))
        command.downgrade(cfg, "0016")
        assert set(voice(url)) == set(OLD_VOICE)  # the two rows go, as saved or not
        left = {r.key for r in asyncio.run(_sql(url, "SELECT key FROM gate_settings"))}
        assert "facility_ready" in left  # the 0016 keys stay
        for key in NEW:
            with pytest.raises(DBAPIError):  # the 0016 constraint is back
                asyncio.run(_sql(url, INSERT, {"k": key, "e": True}))

        command.upgrade(cfg, "0017")  # and back up again, on
        assert voice(url) == {k: k != "voice_rfid" for k in (*OLD_VOICE, *NEW)}
    finally:
        asyncio.run(_admin(server, f'DROP DATABASE "{name}" WITH (FORCE)'))

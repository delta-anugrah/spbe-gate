"""Migration 0015: five voice switches start on, audio_output holds one row, downgrade is clean."""

import asyncio

import pytest
from alembic import command
from conftest import _admin
from sqlalchemy.exc import DBAPIError
from test_migration_0004 import _sql
from test_migration_0013 import _db

VOICE = ("voice_rfid", "voice_plate", "voice_doc", "voice_face", "voice_gate")
ROWS = "SELECT key, enabled FROM gate_settings WHERE key LIKE 'voice_%' ORDER BY key"
OUTPUT = "INSERT INTO audio_output (id, output, updated_by) VALUES (:i, :o, :u)"
TABLE = "SELECT 1 FROM information_schema.tables WHERE table_name = 'audio_output'"


def test_0015_voice_switches_and_audio_output() -> None:
    server, name, url, cfg = _db()
    try:
        command.upgrade(cfg, "0015")
        rows = asyncio.run(_sql(url, ROWS))
        assert {(r.key, r.enabled) for r in rows} == {(k, True) for k in VOICE}
        assert asyncio.run(_sql(url, "SELECT * FROM audio_output")) == []  # no row: tablet

        asyncio.run(_sql(url, "INSERT INTO audio_output DEFAULT VALUES"))
        row = asyncio.run(_sql(url, "SELECT id, output, updated_at FROM audio_output"))[0]
        assert (row.id, row.output) == (1, "tablet") and row.updated_at is not None
        for bad in (
            {"i": 1, "o": "gate", "u": None},  # one row only
            {"i": 2, "o": "gate", "u": None},
            {"i": 1, "o": "speaker", "u": None},
        ):
            with pytest.raises(DBAPIError):
                asyncio.run(_sql(url, OUTPUT, bad))
        with pytest.raises(DBAPIError):
            asyncio.run(
                _sql(url, "INSERT INTO gate_settings (key, enabled) VALUES ('voice_x', true)")
            )

        command.downgrade(cfg, "0014")
        assert asyncio.run(_sql(url, TABLE)) == []
        assert asyncio.run(_sql(url, ROWS)) == []
        command.upgrade(cfg, "0015")  # and back up again
        assert len(asyncio.run(_sql(url, ROWS))) == len(VOICE)
    finally:
        asyncio.run(_admin(server, f'DROP DATABASE "{name}" WITH (FORCE)'))

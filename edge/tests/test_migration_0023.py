"""Migration 0023: audio_output.speed is 85 for a saved row, only 75/85/100; downgrade drops it."""

import asyncio

import pytest
from alembic import command
from conftest import _admin
from sqlalchemy.exc import DBAPIError
from test_migration_0004 import _sql
from test_migration_0013 import _db

COLUMN = (
    "SELECT 1 FROM information_schema.columns "
    "WHERE table_name = 'audio_output' AND column_name = 'speed'"
)


def test_0023_voice_speed() -> None:
    server, name, url, cfg = _db()
    try:
        command.upgrade(cfg, "0022")
        asyncio.run(_sql(url, "INSERT INTO audio_output (output) VALUES ('both')"))
        command.upgrade(cfg, "0023")
        row = asyncio.run(_sql(url, "SELECT output, speed FROM audio_output"))[0]
        assert (row.output, row.speed) == ("both", 85)
        asyncio.run(_sql(url, "UPDATE audio_output SET speed = 75"))
        with pytest.raises(DBAPIError):
            asyncio.run(_sql(url, "UPDATE audio_output SET speed = 50"))

        command.downgrade(cfg, "0022")
        assert asyncio.run(_sql(url, COLUMN)) == []
        assert len(asyncio.run(_sql(url, "SELECT * FROM audio_output"))) == 1  # the row stays
    finally:
        asyncio.run(_admin(server, f'DROP DATABASE "{name}" WITH (FORCE)'))

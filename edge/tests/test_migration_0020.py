"""Migration 0020: a GATE document's reason needs 2 characters, not 10; downgrade keeps old rows."""

import asyncio

import pytest
from alembic import command
from conftest import _admin
from sqlalchemy.exc import DBAPIError
from test_migration_0004 import _sql
from test_migration_0013 import _db, _doc

SITE = "INSERT INTO sites (id, code, name, timezone) VALUES (gen_random_uuid(), 'S', 'S', 'UTC')"
COMPANY = (
    "INSERT INTO companies (id, code, name, kind) VALUES (gen_random_uuid(), 'C', 'C', 'AGENT')"
)


def test_0020_reason_two_characters() -> None:
    server, name, url, cfg = _db()
    try:
        command.upgrade(cfg, "0019")
        asyncio.run(_sql(url, SITE))
        asyncio.run(_sql(url, COMPANY))
        with pytest.raises(DBAPIError):  # 0019 still asks 10
            _doc(url, "LO/1", "GATE", "ok")

        command.upgrade(cfg, "0020")
        _doc(url, "LO/1", "GATE", "ok")
        with pytest.raises(DBAPIError):
            _doc(url, "LO/2", "GATE", " x ")  # one character after trimming

        command.downgrade(cfg, "0019")  # the short row stays (NOT VALID)
        assert [r.reason for r in asyncio.run(_sql(url, "SELECT reason FROM documents"))] == ["ok"]
        with pytest.raises(DBAPIError):  # new writes ask 10 again
            _doc(url, "LO/3", "GATE", "ok")
    finally:
        asyncio.run(_admin(server, f'DROP DATABASE "{name}" WITH (FORCE)'))

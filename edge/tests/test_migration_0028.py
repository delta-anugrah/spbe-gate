"""Migration 0028 (contract C3): a crew reaches the outbox again, its new gate_settings keys are
accepted, and a downgrade retires crews as 0004 did and drops the keys."""

import asyncio
import uuid

import pytest
from alembic import command
from alembic.config import Config
from conftest import EDGE, _admin, _server_url
from sqlalchemy.exc import DBAPIError
from test_migration_0004 import _sql, unsent

from spbe_edge.db.url import alembic_url, with_database

COMPANY = (
    "INSERT INTO companies (id, code, name, kind) "
    "VALUES (gen_random_uuid(), 'M-1', 'PT M', 'AGENT') RETURNING id"
)
CREW = (
    "INSERT INTO crews (id, code, name, role, company_id) "
    "VALUES (gen_random_uuid(), 'DRV-9', 'Budi', 'DRIVER', :c)"
)
SETTING = "INSERT INTO gate_settings (key, enabled) VALUES (:k, true)"


def test_0028_sends_crews_and_downgrades() -> None:
    server = _server_url()
    name = f"spbe_mig_{uuid.uuid4().hex[:8]}"
    asyncio.run(_admin(server, f'CREATE DATABASE "{name}"'))
    url = with_database(server, name)
    cfg = Config(str(EDGE / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", alembic_url(url))
    try:
        command.upgrade(cfg, "0028")
        cid = asyncio.run(_sql(url, COMPANY))[0].id
        asyncio.run(_sql(url, CREW, {"c": cid}))
        for key in ("tablet_register", "plate_from_rfid"):
            asyncio.run(_sql(url, SETTING, {"k": key}))
        assert unsent(url) == {"companies", "crews"}
        with pytest.raises(DBAPIError, match="hard delete"):
            asyncio.run(_sql(url, "DELETE FROM crews"))

        command.downgrade(cfg, "0027")
        assert unsent(url) == {"companies"}  # the crew never leaves the PC
        asyncio.run(_sql(url, "UPDATE crews SET name = 'Budi Dua' WHERE code = 'DRV-9'"))
        assert unsent(url) == {"companies"}
        rows = asyncio.run(_sql(url, "SELECT key FROM gate_settings"))
        assert {"tablet_register", "plate_from_rfid"}.isdisjoint(r.key for r in rows)
    finally:
        asyncio.run(_admin(server, f'DROP DATABASE "{name}" WITH (FORCE)'))

"""Migration 0008 (TODO T-40): the outbox guards go on, and a downgrade takes them off again."""

import asyncio
import uuid

import pytest
from alembic import command
from alembic.config import Config
from conftest import EDGE, _admin, _server_url
from sqlalchemy.exc import DBAPIError
from test_migration_0004 import _sql

from spbe_edge.db.url import alembic_url, with_database

DELETE = "DELETE FROM companies WHERE code = 'NONE'"
FUNC = "SELECT provolatile::text AS v FROM pg_proc WHERE proname = 'outbox_waktu'"


def test_0008_guards_and_downgrades() -> None:
    server = _server_url()
    name = f"spbe_mig_{uuid.uuid4().hex[:8]}"
    asyncio.run(_admin(server, f'CREATE DATABASE "{name}"'))
    url = with_database(server, name)
    cfg = Config(str(EDGE / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", alembic_url(url))
    try:
        command.upgrade(cfg, "0008")
        with pytest.raises(DBAPIError, match="hard delete"):
            asyncio.run(_sql(url, DELETE))
        assert asyncio.run(_sql(url, FUNC))[0].v == "s"

        command.downgrade(cfg, "0007")
        asyncio.run(_sql(url, DELETE))  # no guard: allowed again
        unsent_crew = "INSERT INTO outbox (event_id, kind, payload) VALUES (:e, 'crews', '{}')"
        asyncio.run(_sql(url, unsent_crew, {"e": str(uuid.uuid4())}))
        assert asyncio.run(_sql(url, FUNC))[0].v == "i"
    finally:
        asyncio.run(_admin(server, f'DROP DATABASE "{name}" WITH (FORCE)'))

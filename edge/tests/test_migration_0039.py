"""Migration 0039: the gate events' tables and the event_log switch; downgrade leaves no trace."""

import asyncio
import uuid

import pytest
from alembic import command
from alembic.config import Config
from conftest import EDGE, _admin, _server_url
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from test_migration_0004 import _sql

from spbe_edge.db import repo
from spbe_edge.db.url import alembic_url, with_database

SCHEMA = (
    "SELECT table_name, column_name, data_type, is_nullable FROM information_schema.columns "
    "WHERE table_schema = 'public' UNION ALL "
    "SELECT conrelid::regclass::text, conname, pg_get_constraintdef(oid), '' FROM pg_constraint "
    "WHERE connamespace = 'public'::regnamespace UNION ALL "
    "SELECT tablename, indexname, indexdef, '' FROM pg_indexes WHERE schemaname = 'public' "
    "ORDER BY 1, 2, 3"
)
SWITCH = "INSERT INTO gate_settings (key, enabled) VALUES (:k, true)"
EVENT = (
    "INSERT INTO site_events (id, code, at, source_id, data) "
    "VALUES (gen_random_uuid(), 'TAG', now(), 'tag:1', '{}')"
)


async def _switch_on(url: str) -> bool:
    engine = create_async_engine(url)
    try:
        async with async_sessionmaker(engine)() as s:
            assert "event_log" not in await repo.gate_switches(s)
            return await repo.event_log_on(s)
    finally:
        await engine.dispose()


def test_0039_site_events() -> None:
    server = _server_url()
    name = f"spbe_mig_{uuid.uuid4().hex[:8]}"
    asyncio.run(_admin(server, f'CREATE DATABASE "{name}"'))
    url = with_database(server, name)
    cfg = Config(str(EDGE / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", alembic_url(url))
    try:
        command.upgrade(cfg, "0038")
        before = asyncio.run(_sql(url, SCHEMA))

        command.upgrade(cfg, "0039")
        assert asyncio.run(_switch_on(url)) is False  # no row: off
        asyncio.run(_sql(url, SWITCH, {"k": "event_log"}))
        assert asyncio.run(_switch_on(url)) is True
        with pytest.raises(IntegrityError):
            asyncio.run(_sql(url, SWITCH, {"k": "nonsense"}))
        asyncio.run(_sql(url, EVENT))
        with pytest.raises(IntegrityError):  # one row per source
            asyncio.run(_sql(url, EVENT))

        command.downgrade(cfg, "0038")
        assert asyncio.run(_sql(url, SCHEMA)) == before
        command.upgrade(cfg, "0039")
    finally:
        asyncio.run(_admin(server, f'DROP DATABASE "{name}" WITH (FORCE)'))

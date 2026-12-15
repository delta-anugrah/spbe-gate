"""Migration 0012: disabled_features holds one row per page switched off, outside the outbox."""

import asyncio
import uuid

from alembic import command
from alembic.config import Config
from conftest import EDGE, _admin, _server_url
from test_migration_0004 import _sql

from spbe_edge.db.url import alembic_url, with_database

TABLE = "SELECT to_regclass('disabled_features') IS NOT NULL AS present"
TRIGGERS = (
    "SELECT count(*) AS n FROM pg_trigger"
    " WHERE tgrelid = 'disabled_features'::regclass AND NOT tgisinternal"
)


def test_0012_disabled_features() -> None:
    server = _server_url()
    name = f"spbe_mig_{uuid.uuid4().hex[:8]}"
    asyncio.run(_admin(server, f'CREATE DATABASE "{name}"'))
    url = with_database(server, name)
    cfg = Config(str(EDGE / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", alembic_url(url))
    try:
        command.upgrade(cfg, "0012")
        off = "INSERT INTO disabled_features (feature, updated_by) VALUES ('logbook', :b)"
        asyncio.run(_sql(url, off, {"b": str(uuid.uuid4())}))
        row = asyncio.run(_sql(url, "SELECT feature, updated_at FROM disabled_features"))[0]
        assert row.feature == "logbook" and row.updated_at is not None
        assert asyncio.run(_sql(url, TRIGGERS))[0].n == 0  # no outbox trigger

        command.downgrade(cfg, "0011")
        assert asyncio.run(_sql(url, TABLE))[0].present is False
    finally:
        asyncio.run(_admin(server, f'DROP DATABASE "{name}" WITH (FORCE)'))

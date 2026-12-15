"""Migration 0009: tag_check starts on, a saved choice is kept, a downgrade drops only its row."""

import asyncio
import uuid

from alembic import command
from alembic.config import Config
from conftest import EDGE, _admin, _server_url
from test_migration_0004 import _sql

from spbe_edge.db.url import alembic_url, with_database

ROW = "SELECT enabled, updated_by FROM gate_settings WHERE key = 'tag_check'"


def test_0009_tag_check_on_by_default() -> None:
    server = _server_url()
    name = f"spbe_mig_{uuid.uuid4().hex[:8]}"
    asyncio.run(_admin(server, f'CREATE DATABASE "{name}"'))
    url = with_database(server, name)
    cfg = Config(str(EDGE / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", alembic_url(url))
    try:
        command.upgrade(cfg, "0009")
        assert asyncio.run(_sql(url, ROW))[0].enabled is True

        command.downgrade(cfg, "0008")
        assert asyncio.run(_sql(url, ROW)) == []

        off = "INSERT INTO gate_settings (key, enabled, updated_by) VALUES ('tag_check', false, :b)"
        asyncio.run(_sql(url, off, {"b": str(uuid.uuid4())}))
        command.upgrade(cfg, "0009")
        assert asyncio.run(_sql(url, ROW))[0].enabled is False  # the Developer's off stays
        command.downgrade(cfg, "0008")
        assert asyncio.run(_sql(url, ROW))[0].enabled is False  # and is not removed
    finally:
        asyncio.run(_admin(server, f'DROP DATABASE "{name}" WITH (FORCE)'))

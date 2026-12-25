"""Migration 0038: Skid tank, Truk agen and Plat start switched off; a Developer's own stays."""

import asyncio
import uuid

from alembic import command
from alembic.config import Config
from conftest import EDGE, _admin, _server_url
from test_migration_0004 import _sql

from spbe_edge.db.url import alembic_url, with_database

OFF = "SELECT feature, updated_by FROM disabled_features ORDER BY feature"


def test_0038_menu_ringkas() -> None:
    server = _server_url()
    name = f"spbe_mig_{uuid.uuid4().hex[:8]}"
    asyncio.run(_admin(server, f'CREATE DATABASE "{name}"'))
    url = with_database(server, name)
    cfg = Config(str(EDGE / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", alembic_url(url))
    try:
        command.upgrade(cfg, "0037")
        dev = uuid.uuid4()
        mine = "INSERT INTO disabled_features (feature, updated_by) VALUES ('plat', :b)"
        asyncio.run(_sql(url, mine, {"b": str(dev)}))

        command.upgrade(cfg, "0038")
        rows = asyncio.run(_sql(url, OFF))
        assert [r.feature for r in rows] == ["plat", "skid-tank", "truk-agen"]
        assert rows[0].updated_by == dev  # the Developer's own row is not rewritten

        command.downgrade(cfg, "0037")
        assert [r.feature for r in asyncio.run(_sql(url, OFF))] == ["plat"]
        command.upgrade(cfg, "0038")
    finally:
        asyncio.run(_admin(server, f'DROP DATABASE "{name}" WITH (FORCE)'))

"""Migration 0014: barrier_rules, which barriers of a two-barrier lane open per vehicle type."""

import asyncio
import uuid

import pytest
from alembic import command
from conftest import _admin
from sqlalchemy.exc import DBAPIError
from test_migration_0004 import _sql
from test_migration_0013 import _db

RULE = "INSERT INTO barrier_rules (vehicle_type, barriers, updated_by) VALUES (:t, :b, :u)"
TABLE = "SELECT 1 FROM information_schema.tables WHERE table_name = 'barrier_rules'"


def test_0014_barrier_rules() -> None:
    server, name, url, cfg = _db()
    try:
        command.upgrade(cfg, "0013")
        command.upgrade(cfg, "0014")
        assert asyncio.run(_sql(url, "SELECT * FROM barrier_rules")) == []  # no seed: both
        asyncio.run(_sql(url, RULE, {"t": "SKID_TANK", "b": "left", "u": str(uuid.uuid4())}))
        asyncio.run(_sql(url, RULE, {"t": "AGENT_TRUCK", "b": "both", "u": None}))
        row = asyncio.run(_sql(url, "SELECT updated_at FROM barrier_rules LIMIT 1"))[0]
        assert row.updated_at is not None
        for bad in (
            {"t": "BUS", "b": "left", "u": None},
            {"t": "SKID_TANK", "b": "middle", "u": None},
            {"t": "SKID_TANK", "b": "right", "u": None},  # one rule per vehicle type
        ):
            with pytest.raises(DBAPIError):
                asyncio.run(_sql(url, RULE, bad))
        command.downgrade(cfg, "0013")
        assert asyncio.run(_sql(url, TABLE)) == []
    finally:
        asyncio.run(_admin(server, f'DROP DATABASE "{name}" WITH (FORCE)'))

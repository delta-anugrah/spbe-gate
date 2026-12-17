"""Migration 0019: a visit's one BAST photo moves into bast_photos; downgrade keeps the first."""

import asyncio
from typing import Any

from alembic import command
from conftest import _admin
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool
from test_migration_0004 import _sql
from test_migration_0013 import _db

VISIT = (  # foreign keys off for this row only: the visit's site, vehicle and attempt do not matter
    "INSERT INTO visits (id, site_id, flow, vehicle_id, in_attempt_id, gate_in_at, state{col}) "
    "VALUES (:id, gen_random_uuid(), 'RECEIVING', gen_random_uuid(), gen_random_uuid(), now(), "
    "'IN_SITE'{val})"
)
PHOTO = "00000000-0000-7000-8000-000000000001"
MANUAL = "00000000-0000-7000-8000-000000000002"


async def _visit(url: str, sql: str, params: dict[str, Any]) -> None:
    engine = create_async_engine(url, poolclass=NullPool)
    async with engine.begin() as conn:
        await conn.execute(text("SET LOCAL session_replication_role = replica"))
        await conn.execute(text(sql), params)
    await engine.dispose()


def _photos(url: str, column: str) -> dict[str, Any]:
    rows = asyncio.run(_sql(url, f"SELECT id::text AS id, {column} AS p FROM visits"))
    return {r.id: r.p for r in rows}


def test_0019_bast_photos() -> None:
    server, name, url, cfg = _db()
    try:
        command.upgrade(cfg, "0018")
        old = VISIT.format(col=", bast_photo", val=", :p")
        asyncio.run(_visit(url, old, {"id": PHOTO, "p": "bast/2026/12/17/a.jpg"}))
        asyncio.run(_visit(url, old, {"id": MANUAL, "p": None}))

        command.upgrade(cfg, "0019")
        assert _photos(url, "bast_photos") == {PHOTO: ["bast/2026/12/17/a.jpg"], MANUAL: []}
        two = ["bast/2026/12/17/a.jpg", "bast/2026/12/17/b.jpg"]
        update = "UPDATE visits SET bast_photos = :p WHERE id = :id"
        asyncio.run(_sql(url, update, {"p": two, "id": PHOTO}))

        command.downgrade(cfg, "0018")
        assert _photos(url, "bast_photo") == {PHOTO: "bast/2026/12/17/a.jpg", MANUAL: None}
    finally:
        asyncio.run(_admin(server, f'DROP DATABASE "{name}" WITH (FORCE)'))

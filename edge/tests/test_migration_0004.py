"""Migration 0004 (bpt contract v1 section 11): unsent outbox rows of the four retired kinds never
leave the PC, the five others stay queued, and a downgrade puts the crew trigger back."""

import asyncio
import uuid
from typing import Any

from alembic import command
from alembic.config import Config
from conftest import EDGE, _admin, _server_url
from helpers import BERHENTI
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from spbe_edge.db.url import alembic_url, with_database


async def _sql(url: str, sql: str, params: dict[str, Any] | None = None) -> list[Any]:
    engine = create_async_engine(url, poolclass=NullPool)
    async with engine.begin() as conn:
        r = await conn.execute(text(sql), params or {})
        rows = list(r.fetchall()) if r.returns_rows else []
    await engine.dispose()
    return rows


def unsent(url: str) -> set[str]:
    rows = asyncio.run(_sql(url, "SELECT kind FROM outbox WHERE sent_at IS NULL"))
    return {r.kind for r in rows}


def test_0004_marks_retired_rows_sent_and_downgrades() -> None:
    server = _server_url()
    name = f"spbe_mig_{uuid.uuid4().hex[:8]}"
    asyncio.run(_admin(server, f'CREATE DATABASE "{name}"'))
    url = with_database(server, name)
    cfg = Config(str(EDGE / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", alembic_url(url))
    try:
        command.upgrade(cfg, "0003")
        for kind in (*BERHENTI, "crews", "visits"):  # crews retired here, back in 0028
            asyncio.run(
                _sql(
                    url,
                    "INSERT INTO outbox (event_id, kind, payload) VALUES (:e, :k, '{}'::jsonb)",
                    {"e": str(uuid.uuid4()), "k": kind},
                )
            )

        command.upgrade(cfg, "0004")
        assert unsent(url) == {"visits"}  # queued before the change: it still goes

        company = (
            "INSERT INTO companies (id, code, name, kind) "
            "VALUES (gen_random_uuid(), 'M-1', 'PT M', 'AGENT') RETURNING id"
        )
        cid = asyncio.run(_sql(url, company))[0].id
        crew = (
            "INSERT INTO crews (id, code, name, role, company_id) "
            "VALUES (gen_random_uuid(), 'M-1', 'Budi', 'AMT', :c)"
        )
        asyncio.run(_sql(url, crew, {"c": cid}))
        assert unsent(url) == {"visits", "companies"}

        command.downgrade(cfg, "0003")
        asyncio.run(_sql(url, "UPDATE crews SET name = 'Budi Dua' WHERE code = 'M-1'"))
        assert "crews" in unsent(url)
    finally:
        asyncio.run(_admin(server, f'DROP DATABASE "{name}" WITH (FORCE)'))

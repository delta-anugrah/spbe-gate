import asyncio
import os
import uuid
from collections.abc import AsyncIterator, Iterator
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from spbe_edge.config import load_config
from spbe_edge.db.models import Base
from spbe_edge.db.seed import load_seed_file
from spbe_edge.db.url import alembic_url, with_database

if TYPE_CHECKING:
    from spbe_edge.sim.scenario import Played

EDGE = Path(__file__).parents[1]
SEED = EDGE / "tests" / "fixtures" / "seed_basic.yaml"
FACE_KEY = bytes(range(32))  # test-only key


def _server_url() -> str:
    if url := os.environ.get("SPBE_TEST_PG_URL"):  # CI: postgres from docker compose
        return url
    import pgserver  # dev without Docker: throwaway local Postgres, stopped when pytest exits

    srv = pgserver.get_server(EDGE / ".pgtest", cleanup_mode="stop")
    return str(srv.get_uri()).replace("postgresql://", "postgresql+asyncpg://", 1)


async def _admin(server_url: str, sql: str) -> None:
    engine = create_async_engine(server_url, isolation_level="AUTOCOMMIT", poolclass=NullPool)
    async with engine.connect() as conn:
        await conn.execute(text(sql))
    await engine.dispose()


@pytest.fixture(scope="session")
def pg_url() -> Iterator[str]:
    """A fresh database per test session, migrated with Alembic."""
    server = _server_url()
    name = f"spbe_test_{uuid.uuid4().hex[:8]}"
    asyncio.run(_admin(server, f'CREATE DATABASE "{name}"'))
    url = with_database(server, name)
    cfg = Config(str(EDGE / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", alembic_url(url))
    command.upgrade(cfg, "head")
    yield url
    asyncio.run(_admin(server, f'DROP DATABASE "{name}" WITH (FORCE)'))


@pytest.fixture
def face_key() -> bytes:
    return FACE_KEY


@pytest.fixture
def run_scenario(db: async_sessionmaker[AsyncSession]) -> "Played":
    """SPEC-EDGE §9: a scenario played on the seeded DB, the sim devices and a fake clock."""
    from spbe_edge.sim.scenario import Outcome, Scenario, load_scenario, play  # its tests only

    async def run(path: Path) -> tuple[Scenario, Outcome]:
        scenario = load_scenario(path)
        return scenario, await play(scenario, db, load_config(EDGE / "config.example.yaml"))

    return run


@pytest.fixture
async def db(pg_url: str) -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    """Empty tables + the basic seed, before every test."""
    engine = create_async_engine(pg_url, poolclass=NullPool)
    async with engine.begin() as conn:
        keep = {"roles", "role_permissions"}  # reference data seeded by migration 0005
        tables = ", ".join(t.name for t in Base.metadata.sorted_tables if t.name not in keep)
        await conn.execute(text(f"TRUNCATE {tables} CASCADE"))
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    async with sessions() as s, s.begin():
        await load_seed_file(s, SEED, face_key=FACE_KEY)
    yield sessions
    await engine.dispose()

"""Alembic env (async). URL: alembic's sqlalchemy.url, else the edge config (SPBE_CONFIG + env)."""

import asyncio
import os

from alembic import context
from sqlalchemy import Connection
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from spbe_edge.config import load_config
from spbe_edge.db.models import Base

url = context.config.get_main_option("sqlalchemy.url") or (
    load_config(os.environ.get("SPBE_CONFIG", "config.yaml")).db.url
)


def _migrate(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=Base.metadata, compare_type=True)
    with context.begin_transaction():
        context.run_migrations()


async def _run() -> None:
    engine = create_async_engine(url, poolclass=NullPool)
    async with engine.connect() as connection:
        await connection.run_sync(_migrate)
    await engine.dispose()


asyncio.run(_run())

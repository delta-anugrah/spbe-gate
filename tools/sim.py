"""Play a gate scenario (SPEC-EDGE §9) for a demo: the runner the tests use (sim devices, a fake
clock), on a throwaway database of the local Postgres, then the lane's steps and the verdict.

    edge\\.venv\\Scripts\\python tools\\sim.py run edge\\tests\\scenarios\\receiving_happy.yaml
"""

import argparse
import asyncio
import os
import sys
import uuid
from pathlib import Path

import pgserver
from alembic import command
from alembic.config import Config
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from spbe_edge.config import load_config
from spbe_edge.db import models as m
from spbe_edge.db.seed import load_seed_file
from spbe_edge.db.url import alembic_url, with_database
from spbe_edge.sim.scenario import Outcome, Scenario, differences, load_scenario, play

ROOT = Path(__file__).resolve().parents[1]
EDGE = ROOT / "edge"
SEED = EDGE / "tests" / "fixtures" / "seed_basic.yaml"


async def _admin(server_url: str, sql: str) -> None:
    engine = create_async_engine(server_url, isolation_level="AUTOCOMMIT", poolclass=NullPool)
    async with engine.connect() as conn:
        await conn.execute(text(sql))
    await engine.dispose()


async def _steps(sessions: async_sessionmaker[AsyncSession], sc: Scenario) -> list[str]:
    """The scenario lane's logbook steps, in seconds from the start."""
    async with sessions() as s:
        rows = await s.execute(
            select(m.GateEvent.ts, m.GateEvent.type, m.GateEvent.payload)
            .join(m.Lane, m.Lane.id == m.GateEvent.lane_id)
            .where(m.Lane.code == sc.lane)
            .order_by(m.GateEvent.ts, m.GateEvent.id)
        )
        out = []
        for ts, kind, p in rows:
            at = (ts - sc.start).total_seconds()
            what = f"{p['from']} -> {p['to']} {p['reason'] or ''}" if kind == "STATE_CHANGE" else p
            out.append(f"  {at:6.1f} s  {kind:<12} {what}")
        return out


async def _play(sc: Scenario, url: str) -> Outcome:
    alembic_cfg = Config(str(EDGE / "alembic.ini"))
    alembic_cfg.set_main_option("sqlalchemy.url", alembic_url(url))
    await asyncio.to_thread(command.upgrade, alembic_cfg, "head")
    engine = create_async_engine(url, poolclass=NullPool)
    try:
        sessions = async_sessionmaker(engine, expire_on_commit=False)
        async with sessions() as s, s.begin():
            await load_seed_file(s, SEED, face_key=os.urandom(32))  # a throwaway key
        outcome = await play(sc, sessions, load_config(EDGE / "config.example.yaml"))
        print(f"{sc.name} on {sc.lane}:")
        print("\n".join(await _steps(sessions, sc)))
        return outcome
    finally:
        await engine.dispose()


async def run(path: Path, data: Path) -> int:
    sc = load_scenario(path)
    server = pgserver.get_server(data / "pg", cleanup_mode=None)
    base = str(server.get_uri()).replace("postgresql://", "postgresql+asyncpg://", 1)
    name = f"spbe_sim_{uuid.uuid4().hex[:8]}"
    await _admin(base, f'CREATE DATABASE "{name}"')
    try:
        outcome = await _play(sc, with_database(base, name))
    finally:
        await _admin(base, f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')
    wrong = differences(sc.expect, outcome)
    for key, (want, got) in wrong.items():
        print(f"  {key}: expected {want}, got {got}")
    print("PASS" if not wrong else "FAIL")
    return 0 if not wrong else 1


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("command", choices=["run"])
    parser.add_argument("scenario", type=Path)
    parser.add_argument(
        "--data", type=Path, default=ROOT / ".devdata", help="local Postgres folder"
    )
    args = parser.parse_args()
    args.data.mkdir(exist_ok=True)
    return asyncio.run(run(args.scenario, args.data))


if __name__ == "__main__":
    sys.exit(main())

"""The evidence worker as a process of its own, as in spbe-rekam, for
test_evidence_gate_unchanged.py: it goes over drawn recordings of the scenario's own minutes again
and again until told to stop.

    python tests/evidence_process.py DATABASE_URL

Reads `works|raises|holds FOLDER START`, `free` and `stop` on stdin; says each thing it did."""

import asyncio
import json
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from test_event_evidence import Eyes, Looker
from test_events import CFG

from spbe_edge import event_evidence
from spbe_edge.config import CctvConfig, RecordingConfig
from spbe_edge.db import models as m
from spbe_edge.event_evidence import ASKED, UNTIL, EvidenceWorker
from spbe_edge.event_photos import EventPhotos

HELD_MOST = 20  # transactions with locked rows


def tell(word: str) -> None:
    print(word, flush=True)


class Late:
    """A clock on which the scenario is minutes ago, so that all its files are there."""

    def __init__(self, start: datetime) -> None:
        self.ahead = start + timedelta(minutes=5) - datetime.now(UTC)

    def now(self) -> datetime:
        return datetime.now(UTC) + self.ahead

    async def sleep(self, seconds: float) -> None:
        await asyncio.sleep(seconds)


class Worker(EvidenceWorker):
    mode = "works"
    free = asyncio.Event()

    async def _gate_idle(self) -> None:
        """Harder on the gate than the real one: it does not wait while a pass is open."""

    async def _file(self, *args: Any) -> None:
        await super()._file(*args)
        tell("file")

    async def _write(self, db: AsyncSession, event: m.SiteEvent, new: bool, *args: Any) -> str:
        said = await super()._write(db, event, new, *args)
        if self.mode == "raises":
            tell("raised")
            raise RuntimeError("the worker is broken")
        if self.mode == "holds":
            await db.flush()
            tell("held")
            await self.free.wait()
        tell("loop row" if event.source_id.startswith("pass:loop:") else "camera row")
        return said


async def hold(sessions: async_sessionmaker[AsyncSession], free: asyncio.Event) -> None:
    """Every row of the events, as soon as it is there, until free."""

    async def one(s: AsyncSession) -> None:
        async with s.begin():
            q = select(m.SiteEvent.id).with_for_update(skip_locked=True)
            if rows := list(await s.scalars(q)):
                locked.append(len(rows))
                tell("locked")
                await free.wait()

    locked: list[int] = []
    async with asyncio.TaskGroup() as tasks:
        while not free.is_set() and len(locked) < HELD_MOST:
            tasks.create_task(_with(sessions, one))
            await asyncio.sleep(0.02)


async def _with(sessions: async_sessionmaker[AsyncSession], work: Any) -> None:
    async with sessions() as s:
        await work(s)


async def work(
    sessions: async_sessionmaker[AsyncSession], folder: Path, start: datetime, mode: str
) -> None:
    """All the files the recorder has got to, then all of them again."""
    event_evidence.LATE = timedelta(0)  # else the scenario is over before its files are read
    cfg = CFG.model_copy(
        update={
            "recording": RecordingConfig(dir=str(folder / "rekaman"), mode="terus", segment_s=10),
            "cctv": CctvConfig(foto_dir=str(folder / "foto-bukti")),
        }
    )
    clock, eyes = Late(start), Eyes()
    since = json.dumps({"since": (start - timedelta(hours=1)).isoformat(), "done": {}})
    while True:
        async with sessions() as s, s.begin():
            await s.execute(delete(m.SyncState).where(m.SyncState.key.in_((UNTIL, ASKED))))
            s.add(m.SyncState(key=UNTIL, value=since))
        photos = EventPhotos(cfg.cctv, sessions, clock)
        worker = Worker(cfg, sessions, eyes, eyes, None, photos, clock, lambda: Looker({}))
        worker.mode, idle = mode, 0
        while idle < 5:  # the recorder's time goes on: more files come
            if not await worker.step():
                idle += 1
                await asyncio.sleep(0.01)


async def main(url: str) -> None:
    engine = create_async_engine(url, pool_size=HELD_MOST + 5, max_overflow=20)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    tell("ready")
    while order := (await asyncio.to_thread(sys.stdin.readline)).split():
        mode, folder, start = order[0], Path(order[1]), datetime.fromisoformat(order[2])
        Worker.free = asyncio.Event()
        if mode != "holds":
            Worker.free.set()
        async with asyncio.TaskGroup() as tasks:
            jobs = [tasks.create_task(work(sessions, folder, start, mode))]
            if mode == "holds":
                jobs.append(tasks.create_task(hold(sessions, Worker.free)))
            while (await asyncio.to_thread(sys.stdin.readline)).strip() == "free":
                Worker.free.set()
            Worker.free.set()
            for job in jobs:
                job.cancel()
        tell("stopped")
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1]))

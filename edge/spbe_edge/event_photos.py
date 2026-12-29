"""The CCTV photo of a vehicle no pass knows, for the cloud (`event_photos`, handed over by
serah.py): one frame of cctv.url while it stands on the loop of an idle gate, kept in memory until
the recorder (events.py) has stored its passing, then written to `foto-kejadian`, the folder beside
cctv.foto_dir.

Never in the way of a pass: its own photo (foto_gate.py) comes first, so a second after the vehicle
came the lanes are looked at again before the camera is opened, which may take one viewer only. The
grab has one thread of its own, a daemon: a camera that hangs holds up neither the shared threads
nor the end of the edge. A grab that already runs is not aborted when a pass starts: it holds the
camera at most 5 s (GRAB_S to open, as much to read)."""

import asyncio
import hashlib
import logging
import threading
import time
import uuid
from collections.abc import Callable, Coroutine
from contextlib import suppress
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from spbe_edge.clock import Clock
from spbe_edge.config import CctvConfig
from spbe_edge.db.models import EventPhoto, SiteEvent
from spbe_edge.foto_gate import (
    MAX_UNSENT,
    MAX_UNSENT_BYTES,
    SAPU_S,
    _files,
    _grab,
    _hapus,
    _tulis,
)
from spbe_edge.ids import uuid7

FOLDER = "foto-kejadian"
WAIT_S = 1.0  # from the vehicle's coming to the second look at the lanes
GRAB_S = 2.5  # to open the camera, and again to read its frame
APART = timedelta(seconds=5)  # between two grabs
FORGET = timedelta(minutes=10)  # a grab no passing asked for
HELD = 5  # grabs in memory
KEEP_S = 90 * 86400
log = logging.getLogger(__name__)


class EventPhotos:
    def __init__(
        self, cfg: CctvConfig, sessions: async_sessionmaker[AsyncSession], clock: Clock
    ) -> None:
        self.cfg, self.sessions, self.clock = cfg, sessions, clock
        # no setting of its own: after a rollback the older release would refuse it and not start
        self.folder = Path(cfg.foto_dir).parent / FOLDER if cfg.foto_dir else None
        self.tasks: set[asyncio.Task[Any]] = set()
        self.grabs: dict[uuid.UUID, tuple[datetime, asyncio.Task[bytes | None]]] = {}
        self._busy = False  # a grab is waiting or its thread runs, however long the camera hangs
        self._last: datetime | None = None

    async def run(self) -> None:
        """The start's sweep, then until cancelled."""
        try:
            await self.sweep()
            await asyncio.Event().wait()
        finally:
            await self.stop()

    def _spawn(self, work: Coroutine[Any, Any, Any]) -> asyncio.Task[Any]:
        task = asyncio.create_task(work)
        self.tasks.add(task)
        task.add_done_callback(self.tasks.discard)
        return task

    # --- the grab ------------------------------------------------------------------------------

    def at_loop(self, idle: Callable[[], bool]) -> uuid.UUID | None:
        """A vehicle came on the loop: its photo is started, for `attach`; None if there is none.
        `idle`: no lane of the portal has a pass."""
        if not self.cfg.url or self.folder is None:
            return None
        now = self.clock.now()
        if self._busy or (self._last and timedelta(0) <= now - self._last < APART) or not idle():
            return None
        self._busy, self._last = True, now
        self._forget(now)
        while len(self.grabs) >= HELD:
            del self.grabs[next(iter(self.grabs))]
        grab = uuid7()
        self.grabs[grab] = now, self._spawn(self._take(idle))
        return grab

    def _forget(self, now: datetime) -> None:
        self.grabs = {g: held for g, held in self.grabs.items() if now - held[0] <= FORGET}

    async def _take(self, idle: Callable[[], bool]) -> bytes | None:
        started = False
        try:
            await self.clock.sleep(WAIT_S)
            if not idle():
                return None
            loop = asyncio.get_running_loop()
            done: asyncio.Future[bytes | None] = loop.create_future()

            def ended(webp: bytes | None) -> None:
                self._busy = False
                if not done.done():
                    done.set_result(webp)

            def grab() -> None:
                webp = None
                try:
                    webp = _grab(self.cfg.url, int(GRAB_S * 1000))
                except Exception as e:  # the type only: a message could carry the url
                    log.warning("event photo: the CCTV failed (%s)", type(e).__name__)
                try:
                    loop.call_soon_threadsafe(ended, webp)
                except RuntimeError:
                    pass  # the edge has stopped meanwhile

            threading.Thread(target=grab, name="event-photo", daemon=True).start()
            started = True
        finally:
            if not started:
                self._busy = False
        return await done

    # --- the passing it belongs to -------------------------------------------------------------

    def attach(self, event_id: uuid.UUID, grab: uuid.UUID) -> None:
        """Keep the grab as the photo of this stored passing, in the background."""
        self._forget(self.clock.now())
        if (held := self.grabs.pop(grab, None)) is not None:
            self._spawn(self._attach(event_id, held[1]))

    async def _attach(self, event_id: uuid.UUID, grab: asyncio.Task[bytes | None]) -> None:
        try:
            async with self.sessions() as s:  # one with a visit has the visit's own photo
                q = select(SiteEvent.id).where(SiteEvent.id == event_id)
                if await s.scalar(q.where(SiteEvent.visit_id.is_(None))) is None:
                    return
            webp = await asyncio.wait_for(asyncio.shield(grab), self.cfg.timeout_s)
        except Exception as e:  # the camera still hangs, or the DB is away
            log.warning("event photo of event %s not kept (%s)", event_id, type(e).__name__)
            return
        if webp is None:
            log.warning("event photo of event %s: no frame", event_id)
            return
        await self._keep(event_id, "cctv", webp, tell=True)

    async def store(self, event_id: uuid.UUID, kind: str, webp: bytes) -> bool:
        """The photo's file and row; False if it was not kept."""
        return await self._keep(event_id, kind, webp)

    async def _keep(self, event_id: uuid.UUID, kind: str, webp: bytes, tell: bool = False) -> bool:
        """`tell`: the event says it has its photo, and is sent again."""
        if self.folder is None:
            return False
        photo_id = uuid7()
        path = self.folder / f"{photo_id}.webp"
        kept = False
        try:
            unsent = select(func.count(), func.coalesce(func.sum(EventPhoto.size), 0))
            async with self.sessions() as s:
                n, total = (await s.execute(unsent.where(EventPhoto.sent_at.is_(None)))).one()
            if n >= MAX_UNSENT or total + len(webp) > MAX_UNSENT_BYTES:
                log.warning(
                    "event photo of event %s dropped: %d unsent, %d bytes", event_id, n, total
                )
                return False
            await asyncio.to_thread(_tulis, path, webp)
            async with self.sessions() as s, s.begin():
                if tell:
                    q = select(SiteEvent).where(SiteEvent.id == event_id).with_for_update()
                    if (event := await s.scalar(q)) is None:
                        return False
                    event.data = {**event.data, "photo_note": "OK"}
                    event.revision += 1
                    event.sent_at = event.result = None
                s.add(
                    EventPhoto(
                        photo_id=photo_id,
                        event_id=event_id,
                        kind=kind,
                        sha256=hashlib.sha256(webp).hexdigest(),
                        path=str(path),
                        size=len(webp),
                    )
                )
            kept = True
        except Exception as e:  # a full disk or the DB away: no photo
            log.warning("event photo of event %s not kept (%s)", event_id, type(e).__name__)
        finally:  # also on a cancel: no file without its row
            if not kept:
                with suppress(OSError):
                    path.unlink(missing_ok=True)
        return kept

    # --- the folder ----------------------------------------------------------------------------

    async def sweep(self) -> None:
        """At start: files without an unsent row or over 90 days old go, unsent rows without a
        file are given up."""
        if self.folder is None:
            return
        try:
            await self._sweep(self.folder)
        except Exception as e:  # the DB not up yet: the next start sweeps again
            log.warning("event photos: start sweep failed (%s)", type(e).__name__)

    async def _sweep(self, folder: Path) -> None:
        async with self.sessions() as s, s.begin():
            unsent = select(EventPhoto.photo_id, EventPhoto.path)
            rows = (await s.execute(unsent.where(EventPhoto.sent_at.is_(None)))).all()
            now = time.time()
            files = {p: now - t for p, t in (await asyncio.to_thread(_files, folder)).items()}
            gone = [r.photo_id for r in rows if files.get(r.path, KEEP_S) >= KEEP_S]
            if gone:
                log.warning("event photos: %d without a file or too old, given up", len(gone))
                which = EventPhoto.photo_id.in_(gone)
                await s.execute(update(EventPhoto).where(which).values(sent_at=func.now()))
        known = {r.path for r in rows}
        old = [p for p, age in files.items() if age > (KEEP_S if p in known else SAPU_S)]
        await asyncio.to_thread(_hapus, old)
        if old:
            log.warning("event photos: %d files removed", len(old))

    async def stop(self) -> None:
        """Without waiting for the camera: its thread ends by itself, or with the process."""
        tasks = list(self.tasks)
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)

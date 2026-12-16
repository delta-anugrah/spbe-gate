"""The RFID readers set on the Reader RFID page (rfid_readers, rfid_antennas; SPEC-EDGE §3.3), kept
running as the page changes them: reload() starts, stops or restarts the readers that changed and
rebinds the antennas to their lanes. Their reads go through TagRules onto the bus; what each read
lately, desk antennas too, is kept for the Reader RFID and Tag RFID pages."""

import asyncio
import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from spbe_edge.bus import Bus
from spbe_edge.clock import Clock
from spbe_edge.db.repo import ReaderSetup, rfid_setup
from spbe_edge.devices.base import RfidReader, TagRead
from spbe_edge.devices.fault import Fault
from spbe_edge.devices.rfid import Binding, TagRules, hand_out, take
from spbe_edge.devices.rfid_sim import SimRfidReader
from spbe_edge.devices.rfid_uhf import UhfTcpReader

log = logging.getLogger(__name__)
RELOAD_S = 5.0  # how soon a change saved on the page reaches the readers
SEEN_MAX = 200  # distinct tags kept per reader for the pages
RECENT = timedelta(seconds=30)  # how long a read stays on the pages' list


@dataclass
class SeenTag:
    epc: str
    antenna: int
    rssi: float
    count: int
    first: datetime
    last: datetime


@dataclass(frozen=True)
class ReaderStatus:
    code: str
    connected: bool
    error: Fault | None  # devices/fault.py: a code, not the exception text
    reads: list[SeenTag]  # the latest first


@dataclass
class _Running:
    setup: ReaderSetup
    reader: RfidReader
    task: asyncio.Task[None]
    seen: dict[str, SeenTag] = field(default_factory=dict)


def open_reader(setup: ReaderSetup, clock: Clock) -> RfidReader:
    if setup.driver == "uhf_tcp":
        return UhfTcpReader(setup.host, setup.port, clock)
    return SimRfidReader(clock)  # driver sim: tags come from POST /rfid/readers/{code}/sim


class RfidReaders:
    def __init__(
        self,
        sessions: async_sessionmaker[AsyncSession],
        bus: Bus,
        clock: Clock,
        opener: Callable[[ReaderSetup, Clock], RfidReader] = open_reader,
    ) -> None:
        self._sessions, self._bus, self._clock, self._open = sessions, bus, clock, opener
        self.rules = TagRules({})
        self._running: dict[str, _Running] = {}

    async def run(self) -> None:
        """reload() every RELOAD_S and the decided reads onto the bus, until cancelled."""
        pump = asyncio.create_task(hand_out(self.rules, self._bus, self._clock))
        try:
            while True:
                try:
                    await self.reload()
                except Exception:  # the DB away for a moment: keep the readers as they are, retry
                    log.exception("RFID readers reload failed")
                await asyncio.sleep(RELOAD_S)
        finally:
            pump.cancel()
            await self.stop()

    async def reload(self) -> None:
        async with self._sessions() as s:
            wanted = {r.code: r for r in await rfid_setup(s)}
        for code, running in list(self._running.items()):
            if wanted.get(code, None) is None or not _same_reader(wanted[code], running.setup):
                await self._stop(code)
        for code, setup in wanted.items():
            if code in self._running:
                self._running[code].setup = setup
            else:
                self._start(setup)
        self.rules.rebind(
            {
                (r.code, a.antenna): Binding(a.lane, a.min_rssi)
                for r in wanted.values()
                for a in r.antennas
                if a.lane is not None
            }
        )

    async def stop(self) -> None:
        for code in list(self._running):
            await self._stop(code)

    def status(self) -> list[ReaderStatus]:
        now = self._clock.now()
        out = []
        for code, running in sorted(self._running.items()):
            for epc in [e for e, t in running.seen.items() if now - t.last > RECENT]:
                del running.seen[epc]
            reads = sorted(running.seen.values(), key=lambda t: t.last, reverse=True)
            connected, error = _state(running.reader)
            out.append(ReaderStatus(code, connected, error, reads))
        return out

    def sim(self, code: str) -> SimRfidReader | None:
        """The running sim reader with this code, to put a tag in front of (dev and tests)."""
        running = self._running.get(code)
        return running.reader if running and isinstance(running.reader, SimRfidReader) else None

    def _start(self, setup: ReaderSetup) -> None:
        reader = self._open(setup, self._clock)
        task = asyncio.create_task(take(setup.code, reader, self.rules, self._saw))
        self._running[setup.code] = _Running(setup, reader, task)

    async def _stop(self, code: str) -> None:
        running = self._running.pop(code)
        running.task.cancel()
        await asyncio.gather(running.task, return_exceptions=True)

    def _saw(self, code: str, read: TagRead) -> None:
        running = self._running.get(code)
        if running is None:
            return
        seen = running.seen.get(read.epc)
        if seen is None and len(running.seen) >= SEEN_MAX:  # a flood of tags must not grow memory
            oldest = min(running.seen.values(), key=lambda t: t.last)
            del running.seen[oldest.epc]
        if seen is None:
            running.seen[read.epc] = SeenTag(read.epc, read.antenna, read.rssi, 1, read.ts, read.ts)
        else:
            seen.antenna, seen.rssi, seen.last = read.antenna, read.rssi, read.ts
            seen.count += 1


def _same_reader(a: ReaderSetup, b: ReaderSetup) -> bool:
    """The same connection: only antennas, lanes or the name changed, so it keeps running."""
    return (a.driver, a.host, a.port) == (b.driver, b.host, b.port)


def _state(reader: RfidReader) -> tuple[bool, Fault | None]:
    if isinstance(reader, UhfTcpReader):
        return reader.connected, reader.error
    return True, None  # a sim reader has nothing to connect to

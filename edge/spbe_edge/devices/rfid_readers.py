"""The RFID readers set on the Reader RFID page (rfid_readers, rfid_antennas; SPEC-EDGE §3.3), kept
running as the page changes them: reload() starts, stops or restarts the readers that changed and
rebinds the antennas to their lanes. Their reads go through TagRules onto the bus; what each read
lately, desk antennas too, is kept for the Reader RFID and Tag RFID pages."""

import asyncio
import logging
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from spbe_edge.bus import Bus
from spbe_edge.clock import Clock
from spbe_edge.db.models import RfidReader as RfidReaderRow
from spbe_edge.db.repo import ReaderSetup, move_device, rfid_setup
from spbe_edge.devices.base import RfidReader, TagRead
from spbe_edge.devices.fault import Fault
from spbe_edge.devices.finder import Finder
from spbe_edge.devices.rfid import Binding, TagRules, hand_out, take
from spbe_edge.devices.rfid_electron import ElectronTcpReader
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
    rssi: float | None  # the latest read's; None: the reader sends no RSSI
    strength: int  # the latest read's, 0..100
    count: int
    first: datetime
    last: datetime


@dataclass(frozen=True)
class ReaderStatus:
    code: str
    connected: bool
    error: Fault | None  # devices/fault.py: a code, not the exception text
    firmware: str | None  # None: unknown
    power_dbm: int | None  # what the reader reports it is set to; None: unknown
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
    if setup.driver == "electron_tcp":
        return ElectronTcpReader(
            setup.host,
            setup.port,
            clock,
            power_dbm=setup.power_dbm,
            beep=setup.beep,
            freq_min_ch=setup.freq_min_ch,
            freq_max_ch=setup.freq_max_ch,
            scan_time=setup.scan_time,
            strength_window_s=setup.strength_window_s,
        )
    return SimRfidReader(clock)  # driver sim: tags come from POST /rfid/readers/{code}/sim


class RfidReaders:
    def __init__(
        self,
        sessions: async_sessionmaker[AsyncSession],
        bus: Bus,
        clock: Clock,
        opener: Callable[[ReaderSetup, Clock], RfidReader] = open_reader,
        finder: Finder | None = None,
    ) -> None:
        self._sessions, self._bus, self._clock, self._open = sessions, bus, clock, opener
        self._finder = finder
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
        await self._find()

    async def _find(self) -> None:
        """A uhf_tcp reader away at its host: its new IP onto its row, which the next reload
        restarts it on (and the Reader RFID page shows)."""
        if self._finder is None:
            return
        for code, running in list(self._running.items()):
            if not isinstance(running.reader, UhfTcpReader):
                continue
            key, host = f"rfid:{code}", running.setup.host
            if running.reader.connected:
                self._finder.learn(key, host)
            elif (new := await self._finder.relocate(key, host)) is not None:
                async with self._sessions() as s:
                    await move_device(s, RfidReaderRow, code, host, new)
                    await s.commit()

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
            reader = running.reader
            out.append(
                ReaderStatus(
                    code, connected, error, reader.firmware, reader.power_dbm_actual, reads
                )
            )
        return out

    def sim(self, code: str) -> SimRfidReader | None:
        """The running sim reader with this code, to put a tag in front of (dev and tests)."""
        running = self._running.get(code)
        return running.reader if running and isinstance(running.reader, SimRfidReader) else None

    def running(self, code: str) -> tuple[ReaderSetup, RfidReader, bool] | None:
        """The running reader with this code: its setup, the driver, and whether it is connected."""
        if (running := self._running.get(code)) is None:
            return None
        return running.setup, running.reader, _state(running.reader)[0]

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
            running.seen[read.epc] = SeenTag(
                read.epc, read.antenna, read.rssi, read.strength, 1, read.ts, read.ts
            )
        else:
            seen.antenna, seen.rssi, seen.strength = read.antenna, read.rssi, read.strength
            seen.last = read.ts
            seen.count += 1


def _same_reader(a: ReaderSetup, b: ReaderSetup) -> bool:
    """The same connection and settings: only antennas, lanes or the name changed, so it keeps
    running; any other change (driver, address, power, beep, ...) restarts it."""
    return replace(a, antennas=()) == replace(b, antennas=())


def _state(reader: RfidReader) -> tuple[bool, Fault | None]:
    """A driver that connects says so in connected and error; a sim has nothing to connect to."""
    connected: bool = getattr(reader, "connected", True)
    error: Fault | None = getattr(reader, "error", None)
    return connected, error

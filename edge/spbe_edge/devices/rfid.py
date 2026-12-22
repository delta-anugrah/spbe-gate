"""RFID at the gate (SPEC-EDGE §3.3): which lane a tag read counts for, and the readers' reads on
the bus as lane/{lane}/rfid. A read counts for the lane its (reader, antenna) serves when its RSSI
reaches min_rssi (a read without RSSI always does); the same tag read on another lane within 500 ms
goes to the read of higher strength (as strong: the first); a lane hears a tag in view once every
2 s."""

import asyncio
from collections import deque
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta

from spbe_edge.bus import Bus
from spbe_edge.clock import Clock
from spbe_edge.devices.base import RfidReader, TagRead
from spbe_edge.topics import RFID, RfidRead

RIVAL = timedelta(milliseconds=500)  # a read of the tag on another lane this close competes
REPEAT = timedelta(seconds=2)
TICK_S = 0.1  # how often route() hands out the decided reads


@dataclass(frozen=True)
class Binding:
    """The lane a reader's antenna serves, and the RSSI a read must reach to count for it."""

    lane: str
    min_rssi: float


Bindings = Mapping[tuple[str, int], Binding]  # (reader, antenna): an antenna missing serves no lane


@dataclass(frozen=True)
class LaneTag:
    lane: str
    read: TagRead


class TagRules:
    """offer() each read as it comes; due() hands out those decided by then, oldest first. A read
    is decided once RIVAL has passed: until then a stronger read may come on another lane."""

    def __init__(self, bindings: Bindings) -> None:
        self._lanes = dict(bindings)
        self._waiting: deque[LaneTag] = deque()
        self._recent: dict[str, deque[LaneTag]] = {}  # per EPC, what a waiting read competes with
        self._heard: dict[tuple[str, str], datetime] = {}  # (lane, EPC): the last read handed out

    def rebind(self, bindings: Bindings) -> None:
        """New antennas and lanes (the Reader RFID page changed them); reads offered after count."""
        self._lanes = dict(bindings)

    def offer(self, reader: str, read: TagRead) -> None:
        lane = self._lanes.get((reader, read.antenna))
        if lane is None or (read.rssi is not None and read.rssi < lane.min_rssi):
            return
        tag = LaneTag(lane.lane, read)
        self._waiting.append(tag)
        self._recent.setdefault(read.epc, deque()).append(tag)

    def due(self, now: datetime) -> list[LaneTag]:
        out = []
        while self._waiting and now - self._waiting[0].read.ts >= RIVAL:
            tag = self._waiting.popleft()
            if not self._outread(tag) and not self._repeat(tag):
                self._heard[(tag.lane, tag.read.epc)] = tag.read.ts
                out.append(tag)
        self._forget(now)
        return out

    def _outread(self, tag: LaneTag) -> bool:
        return any(
            other.lane != tag.lane
            and abs(other.read.ts - tag.read.ts) <= RIVAL
            and _strength(other) > _strength(tag)
            for other in self._recent[tag.read.epc]
        )

    def _repeat(self, tag: LaneTag) -> bool:
        last = self._heard.get((tag.lane, tag.read.epc))
        return last is not None and tag.read.ts - last < REPEAT

    def _forget(self, now: datetime) -> None:
        """Drop what no read still waiting (under RIVAL old) can compete with or repeat."""
        for epc, reads in list(self._recent.items()):
            while reads and now - reads[0].read.ts > 2 * RIVAL:
                reads.popleft()
            if not reads:
                del self._recent[epc]
        for key, last in list(self._heard.items()):
            if now - last > RIVAL + REPEAT:
                del self._heard[key]


def _strength(tag: LaneTag) -> tuple[int, float, str]:
    return tag.read.strength, -tag.read.ts.timestamp(), tag.lane  # the lane: a tie still picks one


async def take(
    reader_id: str,
    reader: RfidReader,
    rules: TagRules,
    seen: Callable[[str, TagRead], None] | None = None,
) -> None:
    """A reader's reads offered to `rules` (and each shown to `seen`) until cancelled."""
    await reader.start()
    try:
        async for read in reader.reads():
            if seen is not None:
                seen(reader_id, read)
            rules.offer(reader_id, read)
    finally:
        await reader.stop()


async def hand_out(rules: TagRules, bus: Bus, clock: Clock) -> None:
    """The decided reads onto the bus as lane/{lane}/rfid, every TICK_S, until cancelled."""
    while True:
        await clock.sleep(TICK_S)
        for tag in rules.due(clock.now()):
            r = tag.read
            event = RfidRead(
                ts=r.ts, epc=r.epc, antenna=r.antenna, rssi=r.rssi, strength=r.strength
            )
            bus.publish(tag.lane, RFID, event)


async def route(readers: Mapping[str, RfidReader], rules: TagRules, bus: Bus, clock: Clock) -> None:
    """A fixed set of readers' reads, decided by `rules`, onto the bus, until cancelled."""
    async with asyncio.TaskGroup() as tasks:
        for reader_id, reader in readers.items():
            tasks.create_task(take(reader_id, reader, rules))
        tasks.create_task(hand_out(rules, bus, clock))

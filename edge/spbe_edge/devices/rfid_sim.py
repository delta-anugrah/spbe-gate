"""Sim RFID reader (SPEC-EDGE §3.2): it reads the tags injected into it, by a scenario, a test or
the dev endpoint."""

import asyncio
from collections.abc import AsyncIterator

from spbe_edge.clock import Clock
from spbe_edge.devices.base import TagRead


class SimRfidReader:
    def __init__(self, clock: Clock) -> None:
        self._clock = clock
        self._reads: asyncio.Queue[TagRead | None] = asyncio.Queue()  # None: stopped

    async def start(self) -> None:
        """Nothing to connect to."""

    async def stop(self) -> None:
        self._reads.put_nowait(None)

    def inject(self, epc: str, antenna: int, rssi: float) -> None:
        """A tag in front of `antenna`, read now."""
        self._reads.put_nowait(TagRead(epc, antenna, rssi, self._clock.now()))

    async def reads(self) -> AsyncIterator[TagRead]:
        while (read := await self._reads.get()) is not None:
            yield read

"""Device interfaces (SPEC-EDGE §3.1): the RFID reader, the IO module (barrier relays, loop
inputs) and the camera; each has a real driver and a sim."""

import asyncio
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol, runtime_checkable

import numpy as np
import numpy.typing as npt

Image = npt.NDArray[np.uint8]  # BGR frame, as OpenCV delivers it


@dataclass(frozen=True)
class TagRead:
    epc: str
    antenna: int
    rssi: float | None  # dBm; None: the reader sends none (electron_tcp)
    ts: datetime
    strength: int  # 0..100, higher = stronger: from RSSI, or the reader's read rate (§3.3)


RSSI_WEAK, RSSI_STRONG = -85.0, -45.0  # strength 0 and 100


def rssi_strength(rssi: float) -> int:
    """A read's strength from its RSSI: linear from RSSI_WEAK (0) to RSSI_STRONG (100), clamped."""
    return round(min(max((rssi - RSSI_WEAK) / (RSSI_STRONG - RSSI_WEAK), 0.0), 1.0) * 100)


class RfidReader(Protocol):
    firmware: str | None  # what the reader says it runs; None: unknown
    power_dbm_actual: int | None  # the power the reader reports it is set to; None: unknown

    async def start(self) -> None: ...

    def reads(self) -> AsyncIterator[TagRead]: ...  # ends after stop()

    async def stop(self) -> None: ...


class IoModule(Protocol):
    async def pulse(self, coil: int, ms: int) -> None: ...

    async def set_coil(self, coil: int, on: bool) -> None: ...

    async def read_input(self, idx: int) -> bool: ...


@runtime_checkable
class FreshInput(Protocol):
    """A module whose read_input may answer a cached state (io_esp32): this reads it now."""

    async def read_input_now(self, idx: int) -> bool: ...


class Speaker(Protocol):
    def say(self, clip: str) -> None: ...  # queue a voice clip; never blocks, never raises


@runtime_checkable
class Playable(Protocol):
    """A recorded video the tablet can pause and play (a test video, never a live camera)."""

    @property
    def playing(self) -> bool: ...

    def play(self) -> None: ...

    def pause(self) -> None: ...


class FrameSource(Protocol):
    def latest(self) -> tuple[Image, datetime] | None: ...  # newest frame, non-blocking

    async def frames(self, n: int, interval_ms: int) -> list[tuple[Image, datetime]]: ...


async def sample(
    latest: Callable[[], tuple[Image, datetime] | None], n: int, interval_ms: int
) -> list[tuple[Image, datetime]]:
    """n reads of a source's latest frame, interval_ms apart: frames() of a source that buffers."""
    out = []
    for k in range(n):
        if k:
            await asyncio.sleep(interval_ms / 1000)
        if (frame := latest()) is not None:
            out.append(frame)
    return out

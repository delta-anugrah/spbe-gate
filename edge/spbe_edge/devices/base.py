"""Device interfaces (SPEC-EDGE §3.1). RFID reader and IO module interfaces arrive with M2."""

import asyncio
from collections.abc import Callable
from datetime import datetime
from typing import Protocol, runtime_checkable

import numpy as np
import numpy.typing as npt

Image = npt.NDArray[np.uint8]  # BGR frame, as OpenCV delivers it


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

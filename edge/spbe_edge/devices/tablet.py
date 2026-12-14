"""The gate keeper tablet's own front camera as a face camera (SPEC-EDGE §3.2, driver tablet).

The tablet posts JPEG frames while its face view is open; only the newest is kept, in memory,
and it counts only while fresh, so a face shown seconds ago is never matched again."""

import time
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

from spbe_edge.devices.base import Image, sample

STALE_S = 2.0  # the tablet sends a few frames a second; older means its face view is closed


class TabletSource:
    def __init__(self, stale_s: float = STALE_S, clock: Callable[[], float] = time.monotonic):
        self._stale_s, self._clock = stale_s, clock
        self._latest: tuple[Image, datetime] | None = None
        self._at = float("-inf")
        self._on = True

    @property
    def on(self) -> bool:
        return self._on

    def switch(self, on: bool) -> None:
        """Off: frames are refused and the one held is dropped."""
        self._on = on
        if not on:
            self._latest = None

    def push(self, img: Image) -> None:
        now = datetime.now(UTC)
        if self._latest is not None and now <= self._latest[1]:  # readers tell frames apart by ts
            now = self._latest[1] + timedelta(microseconds=1)
        self._latest, self._at = (img, now), self._clock()

    def latest(self) -> tuple[Image, datetime] | None:
        if self._clock() - self._at > self._stale_s:
            return None
        return self._latest

    async def frames(self, n: int, interval_ms: int) -> list[tuple[Image, datetime]]:
        return await sample(self.latest, n, interval_ms)

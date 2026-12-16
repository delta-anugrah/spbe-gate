"""A camera whose frames a browser pushes, the tablet's own camera (SPEC-EDGE §3.5): the newest
frame while its device keeps sending, held by that one device so two never mix their pictures."""

import time
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

from spbe_edge.devices.base import Image, sample

PUSH_STALE_S = 2.0  # no frame for this long: the device stopped sending, the camera is off


class PushedSource:
    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._latest: tuple[Image, datetime] | None = None
        self._at = float("-inf")
        self._device: str | None = None

    @property
    def on(self) -> bool:
        return self._clock() - self._at < PUSH_STALE_S

    def push(self, img: Image, device: str) -> bool:
        """False while another device is sending."""
        if self.on and device != self._device:
            return False
        now = datetime.now(UTC)
        if self._latest is not None and now <= self._latest[1]:  # readers tell frames apart by ts
            now = self._latest[1] + timedelta(microseconds=1)
        self._latest, self._at, self._device = (img, now), self._clock(), device
        return True

    def latest(self) -> tuple[Image, datetime] | None:
        if not self.on:
            self._latest = None  # a face picture is not kept once the device stopped sending
        return self._latest

    async def frames(self, n: int, interval_ms: int) -> list[tuple[Image, datetime]]:
        return await sample(self.latest, n, interval_ms)

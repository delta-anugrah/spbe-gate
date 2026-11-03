"""Sim camera (SPEC-EDGE §3.2): cycles through the images of a folder, or one image file.
Every latest() call moves to the next image with a fresh timestamp, like a live stream."""

import asyncio
from datetime import UTC, datetime, timedelta
from pathlib import Path

import cv2
import numpy as np

from spbe_edge.devices.base import Image

SUFFIXES = {".jpg", ".jpeg", ".png", ".bmp"}


class FileSource:
    def __init__(self, path: Path) -> None:
        files = (
            [path]
            if path.is_file()
            else sorted(p for p in path.iterdir() if p.suffix.lower() in SUFFIXES)
        )
        self._images = [
            np.asarray(img, np.uint8) for p in files if (img := cv2.imread(str(p))) is not None
        ]
        self._i = 0
        self._last: datetime | None = None

    def latest(self) -> tuple[Image, datetime] | None:
        if not self._images:
            return None
        img = self._images[self._i % len(self._images)]
        self._i += 1
        now = datetime.now(UTC)
        if self._last is not None and now <= self._last:  # consumers tell frames apart by timestamp
            now = self._last + timedelta(microseconds=1)
        self._last = now
        return img, now

    async def frames(self, n: int, interval_ms: int) -> list[tuple[Image, datetime]]:
        out = []
        for k in range(n):
            if k:
                await asyncio.sleep(interval_ms / 1000)
            if (frame := self.latest()) is not None:
                out.append(frame)
        return out

"""Camera grabber for webcams (device index) and RTSP streams (SPEC-EDGE §3.2).

A thread keeps only the newest frame; when the stream can't open or drops, it is reopened with
backoff 1 -> 30 s."""

import asyncio
import sys
import threading
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol

import cv2
import numpy as np

from spbe_edge.config import CameraConfig
from spbe_edge.devices.base import FrameSource, Image
from spbe_edge.devices.file_source import FileSource


class Capture(Protocol):  # the slice of cv2.VideoCapture used here
    def isOpened(self) -> bool: ...  # noqa: N802

    def read(self) -> tuple[bool, Any]: ...

    def release(self) -> None: ...


def _open(src: int | str) -> Capture:
    if isinstance(src, int) and sys.platform == "win32":
        # the default MSMF backend takes seconds to open a webcam
        return cv2.VideoCapture(src, cv2.CAP_DSHOW)
    return cv2.VideoCapture(src)


class CaptureSource:
    def __init__(
        self,
        src: int | str,
        opener: Callable[[int | str], Capture] = _open,
        backoff: tuple[float, float] = (1.0, 30.0),
    ) -> None:
        self.src = src
        self._opener, self._backoff = opener, backoff
        self._latest: tuple[Image, datetime] | None = None
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name=f"camera-{self.src}", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=5)

    def latest(self) -> tuple[Image, datetime] | None:
        with self._lock:
            return self._latest

    async def frames(self, n: int, interval_ms: int) -> list[tuple[Image, datetime]]:
        out = []
        for k in range(n):
            if k:
                await asyncio.sleep(interval_ms / 1000)
            if (frame := self.latest()) is not None:
                out.append(frame)
        return out

    def _run(self) -> None:
        delay = self._backoff[0]
        while not self._stop.is_set():
            cap = self._opener(self.src)
            if cap.isOpened():
                delay = self._backoff[0]
                while not self._stop.is_set():
                    ok, frame = cap.read()
                    if not ok:
                        break
                    with self._lock:
                        self._latest = (np.asarray(frame, np.uint8), datetime.now(UTC))
            cap.release()
            if self._stop.wait(delay):
                return
            delay = min(delay * 2, self._backoff[1])


def open_camera(cfg: CameraConfig) -> FrameSource:
    """Source for a configured camera; CaptureSource still needs start()."""
    if cfg.driver == "file":
        return FileSource(Path(cfg.url))
    return CaptureSource(int(cfg.url) if cfg.driver == "webcam" else cfg.url)

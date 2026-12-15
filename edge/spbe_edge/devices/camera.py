"""Camera grabber for webcams (device index) and RTSP streams (SPEC-EDGE §3.2).

A thread keeps only the newest frame; when the stream can't open or drops, it is reopened with
backoff 1 -> 30 s. A webcam is open only while something reads its frames."""

import sys
import threading
import time
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol

import cv2
import numpy as np

from spbe_edge.config import CameraConfig
from spbe_edge.devices.base import FrameSource, Image, sample
from spbe_edge.devices.file_source import FileSource
from spbe_edge.devices.pushed_source import PushedSource

VIDEO_SUFFIXES = {".mp4", ".avi", ".mov", ".mkv"}
# unread this long, the webcam is closed: its light goes off and other apps can use it
WEBCAM_IDLE_S = 5.0


class Capture(Protocol):  # the slice of cv2.VideoCapture used here
    def isOpened(self) -> bool: ...  # noqa: N802

    def read(self) -> tuple[bool, Any]: ...

    def get(self, prop: int) -> float: ...

    def release(self) -> None: ...


def _open(src: int | str) -> Capture:
    if isinstance(src, int) and sys.platform == "win32":
        # the default MSMF backend takes seconds to open a webcam
        return cv2.VideoCapture(src, cv2.CAP_DSHOW)
    if isinstance(src, str) and src.startswith("rtsp://"):
        # FFmpeg only: another backend's failure message prints the URL, its password included
        return cv2.VideoCapture(src, cv2.CAP_FFMPEG)
    return cv2.VideoCapture(src)


class CaptureSource:
    def __init__(
        self,
        src: int | str,
        opener: Callable[[int | str], Capture] = _open,
        backoff: tuple[float, float] = (1.0, 30.0),
        realtime: bool = False,
        playing: bool = True,
        idle_s: float | None = None,
    ) -> None:
        self.src = src
        self._opener, self._backoff = opener, backoff
        self._realtime = realtime  # a video file: play at its own fps, start over at the end
        self.idle_s = idle_s  # set: opened on the first read, closed after idle_s without one
        self.failed = False  # the last open gave no frame (health; reading would open a webcam)
        self._on = True  # False: switched off on the tablet, closed even while read
        self._read_at = float("-inf")
        self._wanted = threading.Event()  # set by a read: wakes a closed webcam
        self._latest: tuple[Image, datetime] | None = None
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._playing = threading.Event()  # cleared: paused, the last frame stays the latest
        if playing:
            self._playing.set()
        self._thread: threading.Thread | None = None

    @property
    def playing(self) -> bool:
        return self._playing.is_set()

    def play(self) -> None:
        self._playing.set()

    def pause(self) -> None:
        self._playing.clear()

    @property
    def on(self) -> bool:
        return self._on

    def switch(self, on: bool) -> None:
        """Off: closed on the next frame, and kept closed. On: opens again once read."""
        self._on = on
        self._wanted.set()  # wakes a grab thread waiting for a reader

    def start(self) -> None:
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="camera", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._wanted.set()
        if self._thread is not None:
            self._thread.join(timeout=5)

    def latest(self) -> tuple[Image, datetime] | None:
        self._read_at = time.monotonic()
        self._wanted.set()
        with self._lock:
            return self._latest

    async def frames(self, n: int, interval_ms: int) -> list[tuple[Image, datetime]]:
        return await sample(self.latest, n, interval_ms)

    def _unwanted(self) -> bool:
        """Switched off, or (idle_s set) nobody has read a frame for idle_s."""
        if not self._on:
            return True
        return self.idle_s is not None and time.monotonic() - self._read_at > self.idle_s

    def _wait_for_reader(self) -> bool:
        """False once stopped. Blocks while the camera is unwanted."""
        while not self._stop.is_set() and self._unwanted():
            self._wanted.clear()
            if self._unwanted():  # checked again after clear(): a read in between still wakes us
                self._wanted.wait()
        return not self._stop.is_set()

    def _run(self) -> None:
        delay = self._backoff[0]
        while self._wait_for_reader():
            cap = self._opener(self.src)
            frames, unwanted = 0, False
            if cap.isOpened():
                delay = self._backoff[0]
                period = 1 / (cap.get(cv2.CAP_PROP_FPS) or 25.0) if self._realtime else 0.0
                while not self._stop.is_set():
                    if self._unwanted():
                        unwanted = True
                        break
                    ok, frame = cap.read()
                    if not ok:
                        break
                    frames += 1
                    with self._lock:
                        self._latest = (np.asarray(frame, np.uint8), datetime.now(UTC))
                    if period and self._stop.wait(period):
                        break
                    while not self._playing.wait(0.1):
                        if self._stop.is_set():
                            break
            if unwanted:
                with self._lock:
                    self._latest = None  # a reopened webcam must not hand out an old face
            cap.release()
            self.failed = not (frames or unwanted)
            if unwanted or (self._realtime and frames):  # wait for a reader; a video loops now
                continue
            if self._stop.wait(delay):
                return
            delay = min(delay * 2, self._backoff[1])


def open_camera(cfg: CameraConfig) -> FrameSource:
    """Source for a configured camera; CaptureSource still needs start()."""
    if cfg.driver == "file":
        path = Path(cfg.url)
        if path.suffix.lower() in VIDEO_SUFFIXES:  # a test video: waits for the play button
            return CaptureSource(str(path), realtime=True, playing=False)
        return FileSource(path)
    if cfg.driver == "webcam":
        return CaptureSource(int(cfg.url), idle_s=WEBCAM_IDLE_S)
    if cfg.driver == "tablet":  # the tablet pushes its own camera's frames
        return PushedSource()
    return CaptureSource(cfg.url)


class CameraRegistry:
    """One running source per physical camera, shared by every lane and role that points at it
    (a webcam can only be opened once)."""

    def __init__(self, open_fn: Callable[[CameraConfig], FrameSource] = open_camera) -> None:
        self._open = open_fn
        self._sources: dict[tuple[str, str], FrameSource] = {}

    def get(self, cfg: CameraConfig) -> FrameSource:
        key = (cfg.driver, cfg.url)
        if key not in self._sources:
            source = self._open(cfg)
            if isinstance(source, CaptureSource):
                source.start()
            self._sources[key] = source
        return self._sources[key]

    def peek(self, cfg: CameraConfig) -> FrameSource | None:
        """The camera's source if something opened it already; never opens one (health)."""
        return self._sources.get((cfg.driver, cfg.url))

    def drop(self, cfg: CameraConfig) -> None:
        """Close a camera no lane uses any more (its address changed on the Kamera ANPR page)."""
        source = self._sources.pop((cfg.driver, cfg.url), None)
        if isinstance(source, CaptureSource):
            source.stop()

    def stop(self) -> None:
        for source in self._sources.values():
            if isinstance(source, CaptureSource):
                source.stop()
        self._sources.clear()

import threading
import time
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

import cv2
import numpy as np
import pytest

from spbe_edge.config import CameraConfig
from spbe_edge.devices import camera
from spbe_edge.devices.base import Image
from spbe_edge.devices.camera import WEBCAM_IDLE_S, CaptureSource, open_camera
from spbe_edge.devices.file_source import FileSource
from spbe_edge.devices.pushed_source import PUSH_STALE_S, PushedSource


def test_file_source_cycles_images_with_increasing_timestamps(tmp_path: Path) -> None:
    for name, value in (("a.jpg", 10), ("b.jpg", 200)):
        cv2.imwrite(str(tmp_path / name), np.full((8, 8, 3), value, np.uint8))
    source = FileSource(tmp_path)

    got = [source.latest() for _ in range(3)]

    assert all(g is not None for g in got)
    values = [int(g[0][0, 0, 0]) for g in got if g is not None]
    assert [round(v / 10) * 10 for v in values] == [10, 200, 10]
    stamps = [g[1] for g in got if g is not None]
    assert stamps == sorted(stamps) and len(set(stamps)) == 3


class FakeCapture:
    """Yields `frames` frames, then reports a dropped stream (read() -> False)."""

    def __init__(self, frames: int, opened: bool = True) -> None:
        self.left, self.opened = frames, opened
        self.released = False

    def isOpened(self) -> bool:  # noqa: N802 - mirrors cv2.VideoCapture
        return self.opened

    def read(self) -> tuple[bool, Image | None]:
        time.sleep(0.001)
        if self.left <= 0:
            return False, None
        self.left -= 1
        return True, np.zeros((4, 4, 3), np.uint8)

    def get(self, prop: int) -> float:
        return 0.0

    def release(self) -> None:
        self.released = True


def _frame_arrives(source: CaptureSource, timeout: float = 2.0) -> bool:
    until = time.monotonic() + timeout
    while source.latest() is None:
        if time.monotonic() > until:
            return False
        time.sleep(0.01)
    return True


def test_a_webcam_is_open_only_while_something_reads_it() -> None:
    caps: list[FakeCapture] = []

    def opener(_src: int | str) -> FakeCapture:
        caps.append(FakeCapture(10_000))
        return caps[-1]

    source = CaptureSource(0, opener=opener, idle_s=0.1)
    source.start()
    try:
        time.sleep(0.2)
        assert caps == []  # nothing has read it yet: the webcam (and its light) stays off

        assert _frame_arrives(source) and len(caps) == 1

        time.sleep(0.4)  # nobody reads it for longer than idle_s
        assert caps[0].released
        assert source.latest() is None  # its last frame is gone too; this read opens it again
        assert _frame_arrives(source) and len(caps) == 2
    finally:
        source.stop()


def test_a_switched_off_camera_closes_at_once_and_stays_closed_while_read() -> None:
    caps: list[FakeCapture] = []

    def opener(_src: int | str) -> FakeCapture:
        caps.append(FakeCapture(10_000))
        return caps[-1]

    source = CaptureSource(0, opener=opener, idle_s=60.0)
    source.start()
    try:
        assert _frame_arrives(source) and source.on

        source.switch(False)
        time.sleep(0.1)  # the grab thread sees it on its next frame, not idle_s later
        assert caps[0].released and not source.on
        assert not _frame_arrives(source, timeout=0.3)  # read all along, yet it stays closed
        assert len(caps) == 1

        source.switch(True)
        assert _frame_arrives(source) and len(caps) == 2
    finally:
        source.stop()


def test_video_file_plays_in_real_time_and_loops(tmp_path: Path) -> None:
    path = tmp_path / "clip.mp4"
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter.fourcc(*"mp4v"), 25.0, (64, 48))
    for i in range(5):  # 0.2 s of video
        writer.write(np.full((48, 64, 3), i * 40, np.uint8))
    writer.release()

    source = open_camera(CameraConfig(url=str(path), driver="file"))
    assert isinstance(source, CaptureSource)
    assert not source.playing  # a test video waits for the tablet's play button
    source.start()
    source.play()
    try:
        until = time.monotonic() + 3
        while source.latest() is None and time.monotonic() < until:
            time.sleep(0.01)
        first = source.latest()
        time.sleep(0.6)  # three times the clip length: it must have started over
        later = source.latest()
        assert first is not None and later is not None and later[1] > first[1]
    finally:
        source.stop()


def test_a_paused_video_holds_its_frame_until_played() -> None:
    source = CaptureSource(
        "clip.mp4", opener=lambda _src: FakeCapture(10_000), realtime=True, playing=False
    )
    source.start()
    try:
        until = time.monotonic() + 3
        while source.latest() is None and time.monotonic() < until:
            time.sleep(0.01)
        first = source.latest()
        time.sleep(0.2)
        assert first is not None and source.latest() == first  # paused: the first frame stays

        source.play()
        time.sleep(0.2)
        moving = source.latest()
        assert moving is not None and moving[1] > first[1]

        source.pause()
        time.sleep(0.1)
        held = source.latest()
        time.sleep(0.2)
        assert held is not None and source.latest() == held and not source.playing
    finally:
        source.stop()


def test_capture_reconnects_after_failed_open_and_dropped_stream() -> None:
    captures = [FakeCapture(0, opened=False), FakeCapture(2), FakeCapture(10_000)]
    opened: list[int] = []
    lock = threading.Lock()

    def opener(src: int | str) -> FakeCapture:
        with lock:
            opened.append(1)
            return captures[min(len(opened), len(captures)) - 1]

    source = CaptureSource(0, opener=opener, backoff=(0.01, 0.05))
    source.start()
    try:
        until = time.monotonic() + 2.0
        while len(opened) < 3 and time.monotonic() < until:
            time.sleep(0.01)
        time.sleep(0.05)
        assert len(opened) >= 3 and source.latest() is not None
    finally:
        source.stop()


class StallingCapture(FakeCapture):
    """Yields `frames` frames, then blocks in read() until `go` is set, as FFmpeg may."""

    def __init__(self, frames: int, go: threading.Event) -> None:
        super().__init__(frames)
        self.go = go

    def read(self) -> tuple[bool, Image | None]:
        if self.left <= 0:
            self.go.wait()
        return super().read()


def test_a_stalled_stream_hands_out_no_old_frame() -> None:
    go = threading.Event()
    source = CaptureSource("rtsp://cam", opener=lambda _s: StallingCapture(3, go), max_age_s=0.2)
    source.start()
    try:
        assert _frame_arrives(source)
        time.sleep(0.3)  # no new frame for longer than max_age_s: the last truck's plate is gone
        assert source.latest() is None
    finally:
        go.set()
        source.stop()


def _wait(done: Callable[[], bool], timeout: float = 2.0) -> None:
    until = time.monotonic() + timeout
    while not done() and time.monotonic() < until:
        time.sleep(0.005)


def test_a_dropped_stream_hands_out_no_old_frame_while_it_reconnects() -> None:
    first = FakeCapture(3)
    caps = [first]
    source = CaptureSource(  # the reconnect waits 30 s: well past the drop
        "rtsp://cam", opener=lambda _s: caps.pop(0), backoff=(30.0, 30.0), max_age_s=60.0
    )
    source.start()
    try:
        _wait(lambda: first.released)  # 3 frames, then the stream dropped
        assert source.latest() is None  # far younger than max_age_s, yet gone with the stream
    finally:
        source.stop()


def test_a_reconnected_stream_hands_out_its_new_frames() -> None:
    first, second = FakeCapture(3), FakeCapture(10_000)
    caps = [first, second]
    source = CaptureSource("rtsp://cam", opener=lambda _s: caps.pop(0), backoff=(0.05, 0.05))
    source.start()
    try:
        _wait(lambda: first.released)
        dropped_at = datetime.now(UTC)
        assert _frame_arrives(source)  # reopened after the backoff
        new = source.latest()
        assert not caps and new is not None and new[1] > dropped_at
    finally:
        source.stop()


def test_open_camera_maps_drivers_to_sources(tmp_path: Path) -> None:
    webcam = open_camera(CameraConfig(url="0", driver="webcam"))
    rtsp = open_camera(CameraConfig(url="rtsp://cam/stream1", driver="rtsp"))
    folder = open_camera(CameraConfig(url=str(tmp_path), driver="file"))

    assert isinstance(webcam, CaptureSource) and webcam.src == 0
    assert webcam.idle_s == WEBCAM_IDLE_S  # the laptop webcam turns off when nobody watches
    assert isinstance(rtsp, CaptureSource) and rtsp.src == "rtsp://cam/stream1"
    assert rtsp.idle_s is None  # a gate camera stays open: no reconnect delay per vehicle
    assert isinstance(folder, FileSource)
    assert isinstance(open_camera(CameraConfig(url="tablet", driver="tablet")), PushedSource)


FRAME = np.full((4, 4, 3), 7, np.uint8)


def test_a_pushed_camera_is_on_while_its_device_keeps_sending() -> None:
    now = [100.0]
    source = PushedSource(clock=lambda: now[0])
    before = (source.on, source.latest())

    pushed = source.push(FRAME, "tablet-1")
    fresh = source.latest()
    now[0] += PUSH_STALE_S  # the tablet stopped sending
    stale = (source.on, source.latest())

    assert before == (False, None) and pushed
    assert fresh is not None and int(fresh[0][0, 0, 0]) == 7
    assert stale == (False, None)


def test_a_second_device_waits_until_the_first_stops_sending() -> None:
    now = [100.0]
    source = PushedSource(clock=lambda: now[0])
    source.push(FRAME, "tablet-1")

    taken = source.push(FRAME, "laptop-1")
    kept = source.push(FRAME, "tablet-1")
    now[0] += PUSH_STALE_S
    handed_over = source.push(FRAME, "laptop-1")

    assert (taken, kept, handed_over) == (False, True, True)


def test_each_pushed_frame_is_newer_than_the_last() -> None:
    source = PushedSource()
    source.push(FRAME, "tablet-1")
    first = source.latest()
    source.push(FRAME, "tablet-1")  # within the clock's resolution, as on Windows
    second = source.latest()

    assert first is not None and second is not None and second[1] > first[1]


def test_an_rtsp_camera_opens_with_ffmpeg_only(monkeypatch: pytest.MonkeyPatch) -> None:
    """Another backend's failure message would print the URL, its password included."""
    opened: list[tuple[object, ...]] = []
    monkeypatch.setattr(cv2, "VideoCapture", lambda *a: opened.append(a))

    camera._open("rtsp://admin:pw@10.0.0.5:554/Streaming/Channels/101")

    assert opened == [("rtsp://admin:pw@10.0.0.5:554/Streaming/Channels/101", cv2.CAP_FFMPEG)]


def test_rtsp_goes_over_tcp_unless_the_service_says_otherwise() -> None:
    import os

    from spbe_edge.devices import camera

    assert camera.RTSP_TCP == "rtsp_transport;tcp"
    assert os.environ["OPENCV_FFMPEG_CAPTURE_OPTIONS"]  # set by importing camera.py, or by the unit

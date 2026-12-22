"""Mode gerakan's pieces: lasting motion on the sub stream, and the sweep that keeps the pieces
near it for the plate read and deletes the rest."""

import threading
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

from spbe_edge.recording_clips import HOLD_S, PAD_S, Motion, moved, piece_start, small_gray, sweep

T0 = datetime(2026, 12, 22, 12, 0, 0, tzinfo=UTC).timestamp()


def _frame(level: int) -> np.ndarray:
    return np.full((360, 640, 3), level, np.uint8)


def test_a_change_over_enough_pixels_is_motion() -> None:
    dark, light = small_gray(_frame(0)), small_gray(_frame(200))
    assert moved(dark, light)
    assert not moved(dark, dark)
    spot = _frame(0)
    spot[:10, :10] = 255  # a leaf, not a truck
    assert not moved(dark, small_gray(spot))


class _Capture:
    """One frame a call, the clock one second on each, stop set when the frames run out."""

    def __init__(self, frames: list[np.ndarray], clock: list[float], stop: threading.Event) -> None:
        self.frames, self.clock, self.stop = frames, clock, stop

    def grab(self) -> bool:
        if not self.frames:
            self.stop.set()
            return True
        self.clock[0] += 1
        return True

    def retrieve(self) -> tuple[bool, np.ndarray | None]:
        if not self.frames:
            return False, None
        return True, self.frames.pop(0)

    def release(self) -> None:
        pass


def test_only_motion_that_lasts_is_counted() -> None:
    stop, clock = threading.Event(), [T0]
    # still, then 5 s of a changing picture, then still again
    frames = [_frame(0)] * 3 + [_frame(i * 60 % 256) for i in range(1, 6)] + [_frame(0)] * 3
    motion = Motion("rtsp://x", lambda _url: _Capture(list(frames), clock, stop))
    motion.watch(stop, clock=lambda: clock[0])
    assert motion._times and min(motion._times) >= T0 + 4 + HOLD_S
    assert motion.near(T0, T0 + 1) and not motion.near(T0 + 100, T0 + 130)


def test_one_short_change_is_not_motion() -> None:
    stop, clock = threading.Event(), [T0]
    frames = [_frame(0), _frame(200), _frame(0), _frame(0)]
    motion = Motion("rtsp://x", lambda _url: _Capture(list(frames), clock, stop))
    motion.watch(stop, clock=lambda: clock[0])
    assert motion._times == []


def _piece(tmp: Path, start: float) -> Path:
    p = tmp / f"{datetime.fromtimestamp(start, UTC):%Y%m%dT%H%M%SZ}.mp4"
    p.write_bytes(b"x")
    return p


def test_the_sweep_keeps_pieces_near_motion_and_deletes_the_rest(tmp_path: Path) -> None:
    motion = Motion("rtsp://x")
    motion._times = [T0 - 7200, T0 + 10]
    near = _piece(tmp_path, T0)
    far = _piece(tmp_path, T0 + 120)
    fresh = _piece(tmp_path, T0 + 300)
    (tmp_path / "x.mp4").write_bytes(b"x")  # not ffmpeg's name: left alone

    now = T0 + 300 + 30 + PAD_S  # the last piece is not finished long enough yet
    assert piece_start(near) == T0
    assert sweep(tmp_path, 30, now, motion) == [near]
    assert not far.exists() and fresh.exists() and near.exists()
    assert motion._times == [T0 + 10]  # older than an hour: forgotten

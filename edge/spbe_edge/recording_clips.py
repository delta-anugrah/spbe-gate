"""Recording mode gerakan (recording.py): ffmpeg writes clip_s pieces of a camera's main stream into
<camera>/tmp/; its sub stream is watched for lasting motion; a finished piece with motion within
PAD_S of it is read for a plate and kept in <camera>/ only when one is read (every piece with
motion when the plate models are missing); every other piece is deleted."""

import logging
import threading
import time
from collections import Counter
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from spbe_edge.config import AnprConfig
from spbe_edge.vision.anpr.engine import load_anpr
from spbe_edge.vision.anpr.pipeline import read_frame

log = logging.getLogger(__name__)

PAD_S = 20.0  # a piece within this of motion is kept: the truck may enter or leave across a cut
# a truck, not a leaf: pixels stepping CHANGED, over THRESH of the picture, for HOLD_S
CHANGED, THRESH, HOLD_S = 25, 0.05, 3.0
KEEP_MOTION_S = 3600.0  # motion times kept this long: reading a clip on a Celeron takes minutes
EVERY = 10  # read every 10th frame of a clip (2.5 reads/s at 25 fps)
VOTES = 2  # reads of one plate that end a clip's reading early
NAME = "%Y%m%dT%H%M%SZ"  # ffmpeg's piece names, their start in UTC (recording.command)

Reader = Callable[[Path], str | None]  # a clip -> the plate read in it, None: none


def small_gray(frame: np.ndarray) -> np.ndarray:
    gray = cv2.cvtColor(cv2.resize(frame, (320, 180)), cv2.COLOR_BGR2GRAY)
    return cv2.GaussianBlur(gray, (5, 5), 0)


def moved(prev: np.ndarray, cur: np.ndarray) -> bool:
    return float((cv2.absdiff(cur, prev) > CHANGED).mean()) >= THRESH


class Motion:
    """The times of lasting motion on one camera's sub stream, watched in its own thread."""

    def __init__(self, url: str, opener: Callable[[str], Any] = cv2.VideoCapture) -> None:
        self._url, self._open = url, opener
        self._times: list[float] = []
        self._lock = threading.Lock()

    def watch(self, stop: threading.Event, clock: Callable[[], float] = time.time) -> None:
        """About one frame a second compared with the one before, until stop is set."""
        cap, prev, since, last = self._open(self._url), None, None, 0.0
        try:
            while not stop.is_set():
                if not cap.grab():
                    cap.release()
                    stop.wait(5)
                    cap, prev = self._open(self._url), None
                    continue
                now = clock()
                if now - last < 1:
                    continue
                last = now
                ok, frame = cap.retrieve()
                if not ok:
                    continue
                cur = small_gray(frame)
                if prev is not None and moved(prev, cur):
                    since = since or now
                    if now - since >= HOLD_S:
                        with self._lock:
                            self._times.append(now)
                else:
                    since = None
                prev = cur
        finally:
            cap.release()

    def near(self, start: float, end: float) -> bool:
        with self._lock:
            return any(start - PAD_S <= t <= end + PAD_S for t in self._times)

    def forget(self, before: float) -> None:
        with self._lock:
            self._times = [t for t in self._times if t >= before]


def piece_start(piece: Path) -> float | None:
    try:
        return datetime.strptime(piece.stem, NAME).replace(tzinfo=UTC).timestamp()
    except ValueError:
        return None


def sweep(tmp: Path, clip_s: int, now: float, motion: Motion) -> list[Path]:
    """The finished pieces in tmp with motion near them; the finished ones without are deleted.
    A piece still written, or one motion just after may still reach, is left."""
    found = []
    for piece in sorted(tmp.glob("*.mp4")):
        start = piece_start(piece)
        if start is None or now < start + clip_s + PAD_S + 5:
            continue
        if motion.near(start, start + clip_s):
            found.append(piece)
        else:
            piece.unlink(missing_ok=True)
    motion.forget(now - KEEP_MOTION_S)
    return found


def plate_reader(cfg: AnprConfig, base: Path) -> Reader | None:
    """Reads a clip with the gate's own plate models; None: no models (`make models`)."""
    try:
        detector, ocr = load_anpr(cfg, base)
    except FileNotFoundError as e:
        log.warning("recording gerakan: %s, every clip with motion is kept", e)
        return None

    def read(clip: Path) -> str | None:
        cap = cv2.VideoCapture(str(clip))
        hits: Counter[str] = Counter()
        try:
            i = 0
            while cap.grab():
                if i % EVERY == 0:
                    ok, frame = cap.retrieve()
                    if ok and (r := read_frame(np.asarray(frame, np.uint8), detector, ocr, cfg)):
                        hits[r.plate.display] += 1
                        if hits[r.plate.display] >= VOTES:
                            break
                i += 1
        finally:
            cap.release()
        return hits.most_common(1)[0][0] if hits else None

    return read

"""The plate picture the tablet shows beside the live view: per source, the frame a plate was read
in, kept until a different plate is read. The preview offers every frame it analyses; a plate
counts once it is read in NEEDED of the last WINDOW frames, so one misread neither makes nor
replaces a capture. In memory only: the latest capture per source."""

import threading
from collections import deque
from dataclasses import dataclass
from datetime import UTC, datetime

from spbe_edge.devices.base import Image
from spbe_edge.vision.anpr.pipeline import FrameReading
from spbe_edge.vision.anpr.plate_rules import Plate

WINDOW, NEEDED = 3, 2


@dataclass(frozen=True)
class Capture:
    reading: FrameReading
    frame: Image
    at: datetime  # UTC, when this plate was confirmed


@dataclass(frozen=True)
class Scan:
    """The preview's last analysis of a source, read or not: the tablet shows it is still trying."""

    at: datetime  # UTC
    texts: int  # text lines the detector found
    plate: str | None  # the plate this frame read, before the 2-of-3 vote


class PlateCaptures:
    def __init__(self) -> None:
        self._latest: dict[str, Capture] = {}
        self._recent: dict[str, deque[str | None]] = {}
        self._scans: dict[str, Scan] = {}
        self._lock = threading.Lock()  # offered from the previews' executor threads

    def latest(self, source: str) -> Capture | None:
        with self._lock:
            return self._latest.get(source)

    def scan(self, source: str) -> Scan | None:
        with self._lock:
            return self._scans.get(source)

    def offer(
        self, source: str, frame: Image, reading: FrameReading | None, texts: int = 0
    ) -> None:
        key = reading.plate.key if reading else None
        with self._lock:
            plate = reading.plate.display if reading else None
            self._scans[source] = Scan(datetime.now(UTC), texts, plate)
            recent = self._recent.setdefault(source, deque(maxlen=WINDOW))
            recent.append(key)
            current = self._latest.get(source)
            if reading is None or recent.count(key) < NEEDED:
                return
            if current is not None and _covers(current.reading.plate, reading.plate):
                return  # same plate, or a read of it missing letters: the picture stays
            self._latest[source] = Capture(reading, frame, datetime.now(UTC))


def _covers(have: Plate, new: Plate) -> bool:
    """`new` is `have`, or `have` with series letters missing ("N 8764 B" of "N 8764 BI")."""
    return (have.region, have.number) == (new.region, new.number) and have.suffix.startswith(
        new.suffix
    )

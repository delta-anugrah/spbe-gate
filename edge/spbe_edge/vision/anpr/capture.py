"""The plate picture the tablet shows beside the live view: per source, the last frame a plate was
read in. Every read replaces it at once, misreads included (Abel 2026-12-22): the Perangkat page
is a developer's test of what the camera reads, so it shows each read as it is, unvoted. In memory
only: the latest capture per source."""

import threading
from dataclasses import dataclass
from datetime import UTC, datetime

from spbe_edge.devices.base import Image
from spbe_edge.vision.anpr.pipeline import FrameReading


@dataclass(frozen=True)
class Capture:
    reading: FrameReading
    frame: Image
    at: datetime  # UTC, when this plate was read


@dataclass(frozen=True)
class Scan:
    """The preview's last analysis of a source, read or not: the tablet shows it is still trying."""

    at: datetime  # UTC
    texts: int  # text lines the detector found
    plate: str | None  # the plate this frame read


class PlateCaptures:
    def __init__(self) -> None:
        self._latest: dict[str, Capture] = {}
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
        now = datetime.now(UTC)
        with self._lock:
            plate = reading.plate.display if reading else None
            self._scans[source] = Scan(now, texts, plate)
            if reading is not None:  # a frame with no plate keeps the last capture on screen
                self._latest[source] = Capture(reading, frame, now)

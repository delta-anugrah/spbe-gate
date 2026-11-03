"""Stand-ins for the plate models (tests, simulator) until a plate model is trained."""

from collections.abc import Sequence

from spbe_edge.devices.base import Image
from spbe_edge.vision.anpr.base import PlateBox


class FakeDetector:
    """Reports the same boxes on every frame."""

    def __init__(self, boxes: Sequence[PlateBox]) -> None:
        self.boxes = list(boxes)

    def detect(self, img: Image) -> list[PlateBox]:
        return list(self.boxes)


class FakeOcr:
    """Returns the scripted readings in order, one per call, then starts over."""

    def __init__(self, reads: Sequence[tuple[str, float]]) -> None:
        self.reads = list(reads)
        self._calls = 0

    def read(self, crop: Image) -> tuple[str, float]:
        read = self.reads[self._calls % len(self.reads)]
        self._calls += 1
        return read

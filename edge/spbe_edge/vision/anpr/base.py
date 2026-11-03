"""ANPR interfaces (SPEC-EDGE §5)."""

from dataclasses import dataclass
from typing import Protocol

from spbe_edge.devices.base import Image


@dataclass(frozen=True)
class PlateBox:
    bbox: tuple[int, int, int, int]  # x, y, w, h in the frame
    conf: float


class PlateDetector(Protocol):
    def detect(self, img: Image) -> list[PlateBox]: ...


class PlateOcr(Protocol):
    def read(self, crop: Image) -> tuple[str, float]: ...  # raw text, confidence

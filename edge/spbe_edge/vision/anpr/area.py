"""A plate camera's read area (anpr_cameras.read_area, set on the Kamera ANPR page): the detector
looks only inside it, so the camera's clock, the truck's lettering and signs elsewhere cost no
OCR."""

from typing import Self, cast

import cv2
from pydantic import BaseModel, ConfigDict, Field, model_validator

from spbe_edge.devices.base import Image
from spbe_edge.vision.anpr.base import PlateBox, PlateDetector
from spbe_edge.vision.anpr.ppocr import DET_MAX_SIDE

MIN_SIDE = 0.05  # the web page's floor too: a sliver could never hold a plate
EDGE_SLACK = 1e-6  # float sums of the page's rounded fractions


class ReadArea(BaseModel):
    """Fractions of the frame, so the area holds at any resolution."""

    model_config = ConfigDict(frozen=True)

    x: float = Field(ge=0, le=1)
    y: float = Field(ge=0, le=1)
    w: float = Field(ge=MIN_SIDE, le=1)
    h: float = Field(ge=MIN_SIDE, le=1)

    @model_validator(mode="after")
    def _inside(self) -> Self:
        if self.x + self.w > 1 + EDGE_SLACK or self.y + self.h > 1 + EDGE_SLACK:
            raise ValueError("read area runs past the frame")
        return self

    def pixels(self, width: int, height: int) -> tuple[int, int, int, int]:
        """x0, y0, x1, y1 in a frame of this size."""
        x0, y0 = round(self.x * width), round(self.y * height)
        return x0, y0, round((self.x + self.w) * width), round((self.y + self.h) * height)


class AreaDetector:
    """The inner detector on the area only, its longer side shrunk to DET_MAX_SIDE like a whole
    frame's: a narrow area around the bumper keeps more of its pixels, so a plate stays big enough
    to find (Abel 2026-12-22: a 2560 px frame shrunk whole left a held plate ~65 px wide, unseen).
    The cost: at most a DET_MAX_SIDE square, ~1.8x a whole 16:9 frame (pc-spbe-01's Celeron: 0.30 s
    for a whole 2560x1440 frame, 0.38 s for a 50% x 60% area). Its boxes come back in the whole
    frame's pixels, so the OCR crops (full resolution), the drawn boxes and the evidence frame stay
    as they were."""

    def __init__(self, inner: PlateDetector, area: ReadArea) -> None:
        self.inner, self.area = inner, area

    def detect(self, img: Image) -> list[PlateBox]:
        height, width = img.shape[:2]
        x0, y0, x1, y1 = self.area.pixels(width, height)
        part = img[y0:y1, x0:x1]
        if part.size == 0:
            return []
        scale = min(DET_MAX_SIDE / max(x1 - x0, y1 - y0), 1.0)
        if scale < 1.0:
            size = (max(1, round((x1 - x0) * scale)), max(1, round((y1 - y0) * scale)))
            part = cast(Image, cv2.resize(part, size, interpolation=cv2.INTER_AREA))
        return [
            PlateBox(
                (round(x / scale) + x0, round(y / scale) + y0, round(w / scale), round(h / scale)),
                b.conf,
            )
            for b in self.inner.detect(part)
            for x, y, w, h in [b.bbox]
        ]


def within(detector: PlateDetector, area: ReadArea | None) -> PlateDetector:
    return detector if area is None else AreaDetector(detector, area)

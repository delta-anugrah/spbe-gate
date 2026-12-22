"""A plate camera's read area (anpr_cameras.read_area, set on the Kamera ANPR page): the detector
looks only inside it, so the camera's clock, the truck's lettering and signs elsewhere cost no OCR,
and the part it sees keeps more pixels once the detector shrinks it."""

from typing import Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from spbe_edge.devices.base import Image
from spbe_edge.vision.anpr.base import PlateBox, PlateDetector

MIN_SIDE = 0.05  # the web page's floor too: a sliver could never hold a plate


class ReadArea(BaseModel):
    """Fractions of the frame, so the area holds at any resolution."""

    model_config = ConfigDict(frozen=True)

    x: float = Field(ge=0, le=1)
    y: float = Field(ge=0, le=1)
    w: float = Field(ge=MIN_SIDE, le=1)
    h: float = Field(ge=MIN_SIDE, le=1)

    @model_validator(mode="after")
    def _inside(self) -> Self:
        if self.x + self.w > 1 + 1e-6 or self.y + self.h > 1 + 1e-6:
            raise ValueError("read area runs past the frame")
        return self

    def pixels(self, width: int, height: int) -> tuple[int, int, int, int]:
        """x0, y0, x1, y1 in a frame of this size."""
        x0, y0 = round(self.x * width), round(self.y * height)
        return x0, y0, round((self.x + self.w) * width), round((self.y + self.h) * height)


class AreaDetector:
    """The inner detector on the area only; its boxes come back in the whole frame's pixels, so
    the OCR crops, the drawn boxes and the evidence frame stay as they were."""

    def __init__(self, inner: PlateDetector, area: ReadArea) -> None:
        self.inner, self.area = inner, area

    def detect(self, img: Image) -> list[PlateBox]:
        x0, y0, x1, y1 = self.area.pixels(img.shape[1], img.shape[0])
        part = img[y0:y1, x0:x1]
        if part.size == 0:
            return []
        return [
            PlateBox((x + x0, y + y0, w, h), b.conf)
            for b in self.inner.detect(part)
            for x, y, w, h in [b.bbox]
        ]


def within(detector: PlateDetector, area: ReadArea | None) -> PlateDetector:
    return detector if area is None else AreaDetector(detector, area)

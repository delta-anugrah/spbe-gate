"""Plate reading over several frames (SPEC-EDGE §5): each frame votes with its best plate-shaped
reading; the most frequent plate wins, a tie goes to the highest OCR confidence."""

import asyncio
from collections import Counter
from dataclasses import dataclass

from spbe_edge.config import AnprConfig
from spbe_edge.devices.base import FrameSource, Image
from spbe_edge.vision.anpr.base import PlateBox, PlateDetector, PlateOcr
from spbe_edge.vision.anpr.number_row import number_row
from spbe_edge.vision.anpr.plate_rules import Plate, normalize

FRAME_INTERVAL_MS = 150
# each box costs ~1 s of OCR on a site PC's Celeron; the plate is among the tallest text lines
MAX_BOXES = 3


@dataclass(frozen=True)
class FrameReading:
    plate: Plate
    conf: float
    raw_text: str
    box: PlateBox


@dataclass(frozen=True)
class PlateRead:
    plate: str  # display form, "B 9123 KXA"
    key: str  # matching key, "B9123KXA"
    conf: float
    raw_text: str
    votes: int
    frame: Image  # evidence frame; the caller stores it


def read_frame(
    img: Image, detector: PlateDetector, ocr: PlateOcr, cfg: AnprConfig
) -> FrameReading | None:
    """The tallest plate-shaped text line in the frame (plate characters dwarf the expiry row)."""
    boxes = [b for b in detector.detect(img) if b.conf >= cfg.detector.conf]
    for box in sorted(boxes, key=lambda b: (b.bbox[3], b.conf), reverse=True)[:MAX_BOXES]:
        x, y, w, h = box.bbox
        crop = img[max(y, 0) : y + h, max(x, 0) : x + w]
        if crop.size == 0:
            continue
        row = number_row(crop)
        for part in (crop,) if row is None else (row, crop):  # the whole box when the row misreads
            text, conf = ocr.read(part)
            if conf >= cfg.min_text_conf and (plate := normalize(text)) is not None:
                return FrameReading(plate, conf, text, box)
    return None


async def read_plate(
    source: FrameSource, detector: PlateDetector, ocr: PlateOcr, cfg: AnprConfig
) -> PlateRead | None:
    loop = asyncio.get_running_loop()
    readings: list[tuple[FrameReading, Image]] = []
    for img, _ts in await source.frames(cfg.vote_frames, FRAME_INTERVAL_MS):
        reading = await loop.run_in_executor(None, read_frame, img, detector, ocr, cfg)
        if reading is not None:
            readings.append((reading, img))
    if not readings:
        return None
    votes = Counter(r.plate.key for r, _ in readings)
    top = max(votes.values())
    best, frame = max(
        ((r, img) for r, img in readings if votes[r.plate.key] == top), key=lambda p: p[0].conf
    )
    return PlateRead(best.plate.display, best.plate.key, best.conf, best.raw_text, top, frame)

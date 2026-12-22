"""Plate reading over several frames (SPEC-EDGE §5): each frame votes with its best plate-shaped
reading; the most frequent region and number win, then the series letters most frames agree on."""

import asyncio
from dataclasses import dataclass

from spbe_edge.config import AnprConfig
from spbe_edge.devices.base import FrameSource, Image
from spbe_edge.vision.anpr.base import PlateBox, PlateDetector, PlateOcr
from spbe_edge.vision.anpr.number_row import number_row
from spbe_edge.vision.anpr.plate_rules import Plate, normalize

FRAME_INTERVAL_MS = 150
# each box costs ~1 s of OCR on a site PC's Celeron; the plate is among the tallest text lines
MAX_BOXES = 3
# a plate's text line is wider than tall ("B 2590 UZB" ~4:1, a whole plate ~2.4:1) and tall enough
# to read: a lone glyph, a logo or a sliver never reads as a plate, so it takes no OCR slot
MIN_ASPECT, MIN_HEIGHT_PX = 1.5, 10
SUFFIX_VOTES = 2  # frames that must agree on a series letter: one misread adds none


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
    boxes = [b for b in detector.detect(img) if b.conf >= cfg.detector.conf and plate_shaped(b)]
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


def plate_shaped(box: PlateBox) -> bool:
    _, _, w, h = box.bbox
    return h >= MIN_HEIGHT_PX and w >= MIN_ASPECT * h


async def read_plate(
    source: FrameSource, detector: PlateDetector, ocr: PlateOcr, cfg: AnprConfig
) -> PlateRead | None:
    loop = asyncio.get_running_loop()
    readings: list[tuple[FrameReading, Image]] = []
    for img, _ts in await source.frames(cfg.vote_frames, FRAME_INTERVAL_MS):
        reading = await loop.run_in_executor(None, read_frame, img, detector, ocr, cfg)
        if reading is not None:
            readings.append((reading, img))
    return _vote(readings) if readings else None


def _vote(readings: list[tuple[FrameReading, Image]]) -> PlateRead:
    """Region and number: the most frequent pair, a tie to the most confident read. The series
    letters then grow one at a time while SUFFIX_VOTES frames agree on the next, so a frame whose
    read stops short (the plate still driving into the picture) backs the longer read."""
    groups: dict[tuple[str, str], list[tuple[FrameReading, Image]]] = {}
    for item in readings:
        groups.setdefault((item[0].plate.region, item[0].plate.number), []).append(item)
    group = max(groups.values(), key=lambda g: (len(g), max(r.conf for r, _ in g)))
    need = min(SUFFIX_VOTES, len(group))
    suffix = ""
    while True:
        nexts: dict[str, list[float]] = {}
        for r, _ in group:
            if len(r.plate.suffix) > len(suffix) and r.plate.suffix.startswith(suffix):
                nexts.setdefault(r.plate.suffix[len(suffix)], []).append(r.conf)
        if not nexts:
            break
        letter, confs = max(nexts.items(), key=lambda kv: (len(kv[1]), max(kv[1])))
        if len(confs) < need:
            break
        suffix += letter
    best, frame = max(
        ((r, img) for r, img in group if r.plate.suffix.startswith(suffix)), key=lambda p: p[0].conf
    )
    plate = Plate(best.plate.region, best.plate.number, suffix)
    # the reads of this plate, whole, cut short of it, or with a letter past it
    votes = sum(r.plate.suffix[: len(suffix)] == suffix[: len(r.plate.suffix)] for r, _ in group)
    return PlateRead(plate.display, plate.key, best.conf, best.raw_text, votes, frame)

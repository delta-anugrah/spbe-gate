"""The face in a live preview frame, for the tablet to draw over the picture itself: the text stays
sharp at any size and in any language, which text drawn into a shrunk JPEG never is."""

from dataclasses import dataclass

from spbe_edge.config import FaceConfig
from spbe_edge.vision.face.base import Image
from spbe_edge.vision.face.verifier import FrameAnalysis


@dataclass(frozen=True)
class FaceSeen:
    box: tuple[float, float, float, float] | None  # x, y, w, h as shares of the frame
    ratio: float  # frame width / height: the tablet fits the box to the picture it shows
    ok: bool  # good enough to enroll or verify
    reason: str | None  # why not: NO_FACE, a quality reason or DETECTING (liveness not passed)


def seen(img: Image, a: FrameAnalysis, cfg: FaceConfig) -> FaceSeen:
    h, w = img.shape[:2]
    if a.face is None:
        return FaceSeen(None, w / h, False, "NO_FACE")
    x, y, bw, bh = a.face.bbox
    ok = a.valid and a.live >= cfg.live_threshold
    # no liveness verdict on the crew's screen: it reads as still detecting (Abel 2026-12-08)
    reason = None if ok else (a.quality and a.quality.reason) or "DETECTING"
    return FaceSeen((x / w, y / h, bw / w, bh / h), w / h, ok, reason)

"""Shared test helpers: synthetic frames, scripted face models, a list frame source, ANPR config."""

import json
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import cv2
import jsonschema
import numpy as np

from spbe_edge.config import AnprConfig, FaceConfig
from spbe_edge.vision.face.base import Embedding, FaceBox, FaceEngine, Image

SCHEMA = json.loads((Path(__file__).parent / "fixtures" / "spbe-kirim-v1.json").read_text())
# outbox kind -> jenis, the site agent's map (five since 0004, crews again since 0028)
JENIS = {
    "visits": "visit",
    "overrides": "override",
    "vehicles": "kendaraan",
    "companies": "perusahaan",
    "documents": "dokumen",
    "crews": "awak",
}
# the tables that no longer reach the outbox
BERHENTI = ("transactions", "unloading_params", "qc_samplings")


def valid(jenis: str, data: dict[str, Any]) -> None:
    """One item through the contract's schema (Draft202012Validator, the $defs of the file)."""
    event_id = "019a8f3e-7c11-7a2b-9d1e-3f5a6b7c8d90"
    item = {"event_id": event_id, "seq": 1, "jenis": jenis, "data": data}
    jsonschema.Draft202012Validator(SCHEMA).validate({"versi": 1, "kejadian": [item]})


ANPR_CFG = AnprConfig.model_validate(
    {
        "mode": "local",
        "detector": {"model": "models/plate_det.onnx", "conf": 0.5, "input": 640},
        "ocr": {"engine": "paddle_rec", "model_dir": "models/plate_rec"},
        "min_text_conf": 0.6,
        "vote_frames": 5,
    }
)

FACE_CFG = FaceConfig(
    detector="yunet",
    embedder="sface",
    liveness="minifasnet",
    min_face_px=80,
    max_yaw_deg=30,
    min_blur_laplacian=60.0,
    match_threshold=0.363,
    live_threshold=0.8,
    window_frames=7,
    min_votes=3,
    keep_enrollment_photos=False,
)


def textured(low: int = 60, high: int = 200, tag: int = 0, seed: int = 0) -> Image:
    """200x200 noise image (sharp, mid-grey); pixel (0, 0) carries `tag`, outside any face box."""
    img = np.random.default_rng(seed).integers(low, high, (200, 200, 3), dtype=np.uint8)
    img[0, 0, 0] = tag
    return img


def shaken(tag: int = 0, seed: int = 0) -> Image:
    """textured() smeared sideways, as by a tablet that moved: still sharp enough up and down."""
    img = np.asarray(cv2.blur(textured(0, 256, seed=seed), (9, 1)), np.uint8)
    img[0, 0, 0] = tag
    return img


def flat(tag: int = 0) -> Image:
    img = np.full((200, 200, 3), 127, dtype=np.uint8)
    img[0, 0, 0] = tag
    return img


def face_box(x: int = 50, y: int = 50, w: int = 100, nose_dx: float = 0.0) -> FaceBox:
    """Frontal face; nose_dx shifts the nose sideways by that fraction of the eye distance."""
    eye_y, eyes = y + 0.35 * w, (x + 0.3 * w, x + 0.7 * w)
    nose_x = x + 0.5 * w + nose_dx * 0.4 * w
    landmarks = [
        (eyes[0], eye_y),
        (eyes[1], eye_y),
        (nose_x, y + 0.55 * w),
        (x + 0.35 * w, y + 0.75 * w),
        (x + 0.65 * w, y + 0.75 * w),
    ]
    return FaceBox(bbox=(x, y, w, w), landmarks=np.array(landmarks, np.float32), score=0.9)


@dataclass
class Scripted:
    """Detector + embedder + liveness in one, scripted per frame by its tag pixel:
    tag -> (number of faces, embedding direction, live score)."""

    script: Mapping[int, tuple[int, tuple[float, ...], float]]
    name: str = "scripted"
    dim: int = 3

    def _row(self, img: Image) -> tuple[int, tuple[float, ...], float]:
        return self.script[int(img[0, 0, 0])]

    def detect(self, img: Image) -> list[FaceBox]:
        return [face_box() for _ in range(self._row(img)[0])]

    def embed(self, img: Image, face: FaceBox) -> Embedding:
        v = np.array(self._row(img)[1], np.float32)
        return v / np.linalg.norm(v)

    def score(self, img: Image, face: FaceBox) -> float:
        return self._row(img)[2]

    def engine(self) -> FaceEngine:
        return FaceEngine(detector=self, embedder=self, liveness=self)


@dataclass
class ListSource:
    """Hands out each frame once with a fresh timestamp, then keeps repeating the last one."""

    images: list[Image]
    _calls: int = field(default=0)
    _t0: datetime = field(default_factory=lambda: datetime.now(UTC))

    def play(self, images: list[Image]) -> None:
        """Start over with a new set of frames."""
        self.images, self._calls = list(images), 0

    def latest(self) -> tuple[Image, datetime] | None:
        if not self.images:
            return None
        i = min(self._calls, len(self.images) - 1)
        self._calls += 1
        return self.images[i], self._t0 + timedelta(milliseconds=i)

    async def frames(self, n: int, interval_ms: int) -> list[tuple[Image, datetime]]:
        return [f for f in (self.latest() for _ in range(n)) if f is not None]

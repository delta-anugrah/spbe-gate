"""Face pipeline interfaces (SPEC-EDGE §6.1)."""

from dataclasses import dataclass
from typing import Protocol

import numpy as np
import numpy.typing as npt

from spbe_edge.devices.base import Image as Image

Embedding = npt.NDArray[np.float32]  # L2-normalized


@dataclass(frozen=True)
class FaceBox:
    bbox: tuple[int, int, int, int]  # x, y, w, h
    # (5, 2): right eye, left eye, nose tip, right mouth corner, left mouth corner
    landmarks: npt.NDArray[np.float32]
    score: float


class FaceDetector(Protocol):
    def detect(self, img: Image) -> list[FaceBox]: ...


class FaceEmbedder(Protocol):
    name: str
    dim: int

    def embed(self, img: Image, face: FaceBox) -> Embedding: ...


class LivenessChecker(Protocol):
    def score(self, img: Image, face: FaceBox) -> float: ...  # 0..1, 1 = live


@dataclass(frozen=True)
class FaceEngine:
    detector: FaceDetector
    embedder: FaceEmbedder
    liveness: LivenessChecker | None  # None when config says `liveness: none`


def largest(faces: list[FaceBox]) -> FaceBox | None:
    return max(faces, key=lambda f: f.bbox[2] * f.bbox[3], default=None)

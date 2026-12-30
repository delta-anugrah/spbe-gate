"""Quality gate (SPEC-EDGE §6.2): skip frames a face can't be judged on reliably."""

import math
from dataclasses import dataclass

import cv2
import numpy as np
import numpy.typing as npt

from spbe_edge.config import FaceConfig
from spbe_edge.vision.face.base import FaceBox, Image

NOSE_DEPTH = 0.5  # nose-tip depth / eye distance: turns the nose's sideways offset into a rough yaw
# Sharpness at SFace's input size: per camera pixel a nearer face looks blurrier (OQ #11)
BLUR_PX = 112
# A shake wipes out detail along its own direction only; the Laplacian sums them all and misses it
DIRECTIONS = [
    np.array(k, np.float32)
    for k in (
        [[0, 0, 0], [1, -2, 1], [0, 0, 0]],
        [[0, 1, 0], [0, -2, 0], [0, 1, 0]],
        [[0.5, 0, 0], [0, -1, 0], [0, 0, 0.5]],
        [[0, 0, 0.5], [0, -1, 0], [0.5, 0, 0]],
    )
]
# shortcut: set on public portraits with a made-up shake (2026-12-30), tune it on tab Wajah Gagal
MIN_STEADY = 0.18


@dataclass(frozen=True)
class Quality:
    reason: str | None  # TOO_SMALL | YAW | DARK | BRIGHT | BLUR; None = good
    yaw_deg: float  # signed, see estimate_yaw
    blur: float
    brightness: float
    steady: float  # detail in the blurriest direction over the sharpest: near 0 when shaken

    @property
    def ok(self) -> bool:
        return self.reason is None

    @property
    def enroll_reason(self) -> str | None:
        """Stricter than the gate, where a shaken frame only votes badly: here it would stay as the
        crew's template, and two shaken faces of different people look alike."""
        return self.reason or ("BLUR" if self.steady < MIN_STEADY else None)


def estimate_yaw(landmarks: npt.NDArray[np.float32]) -> float:
    """Degrees, > 0 when the face turned to its own left (in the camera's picture, not mirrored)."""
    right_eye_x, left_eye_x, nose_x = landmarks[0][0], landmarks[1][0], landmarks[2][0]
    eye_dist = left_eye_x - right_eye_x
    if abs(eye_dist) < 1e-6:
        return math.copysign(90.0, nose_x - right_eye_x)
    offset = (nose_x - (right_eye_x + left_eye_x) / 2) / eye_dist
    return math.degrees(math.atan(offset / NOSE_DEPTH))


def steadiness(face_px: npt.NDArray[np.uint8]) -> float:
    detail = [float(cv2.filter2D(face_px, cv2.CV_32F, k).var()) for k in DIRECTIONS]
    return min(detail) / max(detail) if max(detail) > 0 else 1.0


def check_quality(img: Image, face: FaceBox, cfg: FaceConfig) -> Quality:
    x, y, w, h = face.bbox
    crop = cv2.cvtColor(img[max(y, 0) : y + h, max(x, 0) : x + w], cv2.COLOR_BGR2GRAY)
    yaw = estimate_yaw(face.landmarks)
    small = cv2.resize(crop, (BLUR_PX, BLUR_PX), interpolation=cv2.INTER_AREA)
    face_px = np.asarray(small, np.uint8)
    blur = float(cv2.Laplacian(face_px, cv2.CV_64F).var())
    brightness = float(crop.mean())
    reason = None
    if w < cfg.min_face_px:
        reason = "TOO_SMALL"
    elif abs(yaw) > cfg.max_yaw_deg:
        reason = "YAW"
    elif brightness < 40:
        reason = "DARK"
    elif brightness > 220:
        reason = "BRIGHT"
    elif blur < cfg.min_blur_laplacian:
        reason = "BLUR"
    return Quality(reason, yaw, blur, brightness, steadiness(face_px))

"""MiniFASNet liveness (Silent-Face-Anti-Spoofing, Apache-2.0): two models on 2.7x and 4.0x crops
of the face, fused into one ONNX by tools/face/export_minifasnet.py. Score = P(real face)."""

from pathlib import Path

import cv2
import numpy as np
import numpy.typing as npt
import onnxruntime as ort

from spbe_edge.vision.face.base import FaceBox, Image


def crop_box(
    img_w: int, img_h: int, bbox: tuple[int, int, int, int], scale: float
) -> tuple[int, int, int, int]:
    """Port of Silent-Face CropImage._get_new_box: the scaled face box, pushed inside the image."""
    x, y, bw, bh = bbox
    scale = min((img_h - 1) / bh, (img_w - 1) / bw, scale)
    w, h = bw * scale, bh * scale
    cx, cy = x + bw / 2, y + bh / 2
    x1, y1, x2, y2 = cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2
    if x1 < 0:
        x2, x1 = x2 - x1, 0
    if y1 < 0:
        y2, y1 = y2 - y1, 0
    if x2 > img_w - 1:
        x1, x2 = x1 - (x2 - img_w + 1), img_w - 1
    if y2 > img_h - 1:
        y1, y2 = y1 - (y2 - img_h + 1), img_h - 1
    return int(x1), int(y1), int(x2), int(y2)


def _patch(img: Image, bbox: tuple[int, int, int, int], scale: float) -> npt.NDArray[np.float32]:
    h, w = img.shape[:2]
    x1, y1, x2, y2 = crop_box(w, h, bbox, scale)
    patch = cv2.resize(img[y1 : y2 + 1, x1 : x2 + 1], (80, 80))
    return np.asarray(patch, np.float32).transpose(2, 0, 1)[None]  # BGR, 0..255, NCHW


class MiniFasNet:
    def __init__(self, model: Path) -> None:
        self._session = ort.InferenceSession(str(model), providers=["CPUExecutionProvider"])

    def score(self, img: Image, face: FaceBox) -> float:
        feeds = {"crop_2_7": _patch(img, face.bbox, 2.7), "crop_4_0": _patch(img, face.bbox, 4.0)}
        return float(self._session.run(None, feeds)[0][0])

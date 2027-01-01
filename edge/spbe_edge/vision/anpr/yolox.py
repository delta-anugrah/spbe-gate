"""YOLOX plate detector (Megvii, Apache-2.0) for the plate model trained per tools/anpr/TRAINING.md,
exported by YOLOX's tools/export_onnx.py without decode_in_inference: grids are decoded here."""

from pathlib import Path

import cv2
import numpy as np
import numpy.typing as npt

from spbe_edge.devices.base import Image
from spbe_edge.vision.anpr.base import PlateBox
from spbe_edge.vision.onnx import session

STRIDES = (8, 16, 32)
NMS_IOU = 0.45


class YoloxDetector:
    name = "yolox-plate"

    def __init__(self, model: Path, input_size: int, conf: float) -> None:
        self._session = session(model)
        self._input = self._session.get_inputs()[0].name
        self._size, self._conf = input_size, conf

    def detect(self, img: Image) -> list[PlateBox]:
        raw, ratio = self._raw(img)
        return decode(raw, self._size, ratio, self._conf)

    def _raw(self, img: Image) -> tuple[npt.NDArray[np.float32], float]:
        h, w = img.shape[:2]
        ratio = min(self._size / h, self._size / w)
        canvas = np.full((self._size, self._size, 3), 114, np.uint8)  # YOLOX letterbox, top-left
        nh, nw = int(h * ratio), int(w * ratio)
        canvas[:nh, :nw] = cv2.resize(img, (nw, nh))
        x = canvas.transpose(2, 0, 1)[None].astype(np.float32)
        return np.asarray(self._session.run(None, {self._input: x})[0], np.float32), ratio


def decode(
    raw: npt.NDArray[np.float32], input_size: int, ratio: float, conf: float
) -> list[PlateBox]:
    """YOLOX grid outputs (1, N, 5 + classes) -> boxes in the original frame, after NMS."""
    grids, strides = [], []
    for s in STRIDES:
        n = input_size // s
        ys, xs = np.mgrid[:n, :n]
        grids.append(np.stack((xs, ys), -1).reshape(-1, 2))
        strides.append(np.full((n * n, 1), s))
    grid, stride = np.concatenate(grids), np.concatenate(strides)
    pred = raw[0]
    centers = (pred[:, :2] + grid) * stride
    sizes = np.exp(pred[:, 2:4]) * stride
    scores = pred[:, 4] * pred[:, 5:].max(1)
    keep = scores >= conf
    xywh = np.hstack((centers - sizes / 2, sizes))[keep] / ratio
    kept_scores = scores[keep]
    picked = cv2.dnn.NMSBoxes(xywh.tolist(), kept_scores.tolist(), conf, NMS_IOU)
    boxes = []
    for i in np.asarray(picked, np.int64).reshape(-1):
        x, y, w, h = (int(round(v)) for v in xywh[i])
        boxes.append(PlateBox((x, y, w, h), float(kept_scores[i])))
    return boxes

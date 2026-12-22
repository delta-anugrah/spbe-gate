"""PaddleOCR (PP-OCR, Apache-2.0) through onnxruntime: DB text detector + CTC text recognizer.

The detector stands in for a plate detector until a YOLOX plate model is trained: it finds text
lines, merge_lines joins the word boxes of one line. Pre/post-processing follows RapidOCR."""

import math
from pathlib import Path

import cv2
import numpy as np
import yaml

from spbe_edge.devices.base import Image
from spbe_edge.vision.anpr.base import PlateBox
from spbe_edge.vision.onnx import session

# 736 on the gate video: as many plates as 960, fewer half-read, 35% faster (640 lost 1/3)
DET_MAX_SIDE = 736
BIN_THRESH, BOX_THRESH, UNCLIP = 0.3, 0.5, 1.6
REC_HEIGHT, REC_MIN_WIDTH = 48, 320


class PpOcrDetector:
    name = "ppocr-text"

    def __init__(self, model: Path) -> None:
        self._session = session(model)
        self._input = self._session.get_inputs()[0].name

    def detect(self, img: Image) -> list[PlateBox]:
        h, w = img.shape[:2]
        ratio = min(DET_MAX_SIDE / max(h, w), 1.0)
        rh, rw = max(32, round(h * ratio / 32) * 32), max(32, round(w * ratio / 32) * 32)
        x = (cv2.resize(img, (rw, rh)).astype(np.float32) / 255 - 0.5) / 0.5
        prob = self._session.run(None, {self._input: x.transpose(2, 0, 1)[None]})[0][0, 0]
        mask = cv2.dilate((prob > BIN_THRESH).astype(np.uint8), np.ones((2, 2), np.uint8))
        contours, _ = cv2.findContours(mask, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
        scale = np.array((w / rw, h / rh))
        boxes = []
        for contour in contours:
            (cx, cy), (bw, bh), angle = cv2.minAreaRect(contour)
            if min(bw, bh) < 3:
                continue
            x0, y0, cw, ch = cv2.boundingRect(contour)
            score = float(
                prob[y0 : y0 + ch, x0 : x0 + cw][mask[y0 : y0 + ch, x0 : x0 + cw] > 0].mean()
            )
            if score < BOX_THRESH:
                continue
            grow = bw * bh * UNCLIP / (2 * (bw + bh))  # DB unclip: area * ratio / perimeter
            corners = cv2.boxPoints(((cx, cy), (bw + 2 * grow, bh + 2 * grow), angle)) * scale
            x1, y1 = np.maximum(corners.min(0), 0)
            x2, y2 = np.minimum(corners.max(0), (w, h))
            boxes.append(PlateBox((int(x1), int(y1), int(x2 - x1), int(y2 - y1)), score))
        return [widen(line, w) for line in merge_lines(boxes)]


def widen(box: PlateBox, img_width: int) -> PlateBox:
    """One line height more on each side. A plate's region letter often sits past a wide gap at the
    plate edge and gets no DB box of its own; without it 'N 8635 UH' reads '8635UH' = 'B 635 UH'."""
    x, y, w, h = box.bbox
    x1, x2 = max(x - h, 0), min(x + w + h, img_width)
    return PlateBox((x1, y, x2 - x1, h), box.conf)


def merge_lines(boxes: list[PlateBox], max_gap: float = 1.0) -> list[PlateBox]:
    """Join boxes on one text line: vertical overlap >= half the smaller box, horizontal gap at
    most max_gap line heights. Plates are often detected word by word."""
    lines: list[PlateBox] = []
    for box in sorted(boxes, key=lambda b: b.bbox[0]):
        for i, line in enumerate(lines):
            if _same_line(line, box, max_gap):
                lines[i] = _union(line, box)
                break
        else:
            lines.append(box)
    return lines


def _same_line(a: PlateBox, b: PlateBox, max_gap: float) -> bool:
    ax, ay, aw, ah = a.bbox
    bx, by, bw, bh = b.bbox
    overlap = min(ay + ah, by + bh) - max(ay, by)
    gap = max(bx - (ax + aw), ax - (bx + bw), 0)
    return overlap >= 0.5 * min(ah, bh) and gap <= max_gap * max(ah, bh)


def _union(a: PlateBox, b: PlateBox) -> PlateBox:
    x1, y1 = min(a.bbox[0], b.bbox[0]), min(a.bbox[1], b.bbox[1])
    x2 = max(a.bbox[0] + a.bbox[2], b.bbox[0] + b.bbox[2])
    y2 = max(a.bbox[1] + a.bbox[3], b.bbox[1] + b.bbox[3])
    return PlateBox((x1, y1, x2 - x1, y2 - y1), min(a.conf, b.conf))


def characters(folder: Path, meta: dict[str, str]) -> list[str]:
    """The model metadata (RapidOCR export), else a dict.txt (paddle2onnx export of a fine-tuned
    model), else the inference.yml PaddleOCR ships beside its ONNX models."""
    if "character" in meta:
        return meta["character"].splitlines()
    if (listing := folder / "dict.txt").exists():
        return listing.read_text(encoding="utf-8").splitlines()
    spec = yaml.safe_load((folder / "inference.yml").read_text(encoding="utf-8"))
    return [str(c) for c in spec["PostProcess"]["character_dict"]]


class PpOcrRecognizer:
    """CTC text recognizer; its characters come from `characters`."""

    def __init__(self, model: Path) -> None:
        self._session = session(model)
        self._input = self._session.get_inputs()[0].name
        chars = characters(model.parent, self._session.get_modelmeta().custom_metadata_map)
        self._chars = ["", *chars, " "]  # 0 = CTC blank; PaddleOCR appends the space
        classes = self._session.get_outputs()[0].shape[-1]
        if isinstance(classes, int) and classes != len(self._chars):
            raise ValueError(f"{model}: {classes} classes but {len(self._chars)} characters")

    def read(self, crop: Image) -> tuple[str, float]:
        h, w = crop.shape[:2]
        resized_w = math.ceil(REC_HEIGHT * w / h)
        resized = cv2.resize(crop, (resized_w, REC_HEIGHT)).astype(np.float32)
        x = np.zeros((1, 3, REC_HEIGHT, max(REC_MIN_WIDTH, resized_w)), np.float32)
        x[0, :, :, :resized_w] = (resized.transpose(2, 0, 1) / 255 - 0.5) / 0.5
        probs = self._session.run(None, {self._input: x})[0][0]
        idx, best = probs.argmax(1), probs.max(1)
        keep = np.r_[True, idx[1:] != idx[:-1]] & (idx != 0)
        text = "".join(self._chars[i] for i in idx[keep])
        return text, float(best[keep].mean()) if keep.any() else 0.0

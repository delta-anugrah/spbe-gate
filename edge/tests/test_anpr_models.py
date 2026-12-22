"""PaddleOCR models on a synthetic plate (skipped until `make models`); YOLOX decoding by hand."""

import math
from pathlib import Path

import cv2
import numpy as np
import pytest
from helpers import ANPR_CFG as CFG
from helpers import ListSource

from spbe_edge.vision.anpr.base import PlateBox
from spbe_edge.vision.anpr.engine import PPOCR_DET, load_anpr
from spbe_edge.vision.anpr.pipeline import read_plate
from spbe_edge.vision.anpr.plate_rules import normalize
from spbe_edge.vision.anpr.ppocr import characters, merge_lines, widen
from spbe_edge.vision.anpr.yolox import decode
from spbe_edge.vision.face.base import Image

EDGE = Path(__file__).parents[1]
needs_models = pytest.mark.skipif(
    not (EDGE / "models" / PPOCR_DET).exists(), reason="run `make models` first"
)


def synthetic_plate() -> Image:
    """A 640x480 frame with a white plate: big 'B 9123 KXA' and the small expiry row under it."""
    img = np.full((480, 640, 3), 90, np.uint8)
    cv2.rectangle(img, (110, 150), (530, 330), (245, 245, 245), -1)
    cv2.putText(img, "B 9123 KXA", (135, 255), cv2.FONT_HERSHEY_DUPLEX, 2.0, (20, 20, 20), 5)
    cv2.putText(img, "08.27", (270, 310), cv2.FONT_HERSHEY_DUPLEX, 0.9, (20, 20, 20), 2)
    return img


@needs_models
def test_paddle_detector_and_recognizer_read_the_plate_line() -> None:
    detector, ocr = load_anpr(CFG, EDGE)
    img = synthetic_plate()

    boxes = detector.detect(img)
    x, y, w, h = max(boxes, key=lambda b: b.bbox[3]).bbox
    text, conf = ocr.read(img[y : y + h, x : x + w])

    assert len(boxes) == 2  # plate line + expiry row
    plate = normalize(text)
    assert plate is not None and plate.display == "B 9123 KXA" and conf > 0.9


@needs_models
async def test_read_plate_votes_over_real_model_readings() -> None:
    detector, ocr = load_anpr(CFG, EDGE)

    r = await read_plate(ListSource([synthetic_plate()] * 5), detector, ocr, CFG)

    assert r is not None and (r.plate, r.votes) == ("B 9123 KXA", 5)


def test_characters_prefer_metadata_then_dict_txt_then_inference_yml(tmp_path: Path) -> None:
    (tmp_path / "inference.yml").write_text(
        "PostProcess:\n  character_dict: ['0', '1', A]\n", encoding="utf-8"
    )
    assert characters(tmp_path, {}) == ["0", "1", "A"]

    (tmp_path / "dict.txt").write_text("B\nC\n", encoding="utf-8")
    assert characters(tmp_path, {}) == ["B", "C"]
    assert characters(tmp_path, {"character": "X\nY"}) == ["X", "Y"]


def test_merge_lines_joins_word_boxes_that_share_a_line() -> None:
    words = [PlateBox((100, 200, 30, 40), 0.9), PlateBox((150, 202, 120, 40), 0.9)]
    words += [PlateBox((290, 199, 90, 41), 0.8)]
    date_row = PlateBox((180, 260, 80, 20), 0.9)

    merged = merge_lines([*words, date_row])

    assert sorted((b.bbox, b.conf) for b in merged) == [
        ((100, 199, 280, 43), 0.8),  # union of the words, weakest word's score
        ((180, 260, 80, 20), 0.9),
    ]


def test_text_lines_are_widened_to_reach_a_region_letter_past_a_gap() -> None:
    # 'N   8635 UH': the DB detector boxes '8635 UH'; the lone N at the plate edge gets no box
    line = PlateBox((100, 50, 80, 20), 0.9)

    assert widen(line, img_width=640) == PlateBox((80, 50, 120, 20), 0.9)
    assert widen(line, img_width=190).bbox == (80, 50, 110, 20)  # clipped to the frame
    assert widen(PlateBox((5, 50, 80, 20), 0.9), img_width=640).bbox == (0, 50, 105, 20)


def _cell(
    raw: np.ndarray, stride: int, gx: int, gy: int, box: tuple[int, int], score: float
) -> None:
    """Write one YOLOX prediction: a box of `box` px centred on grid cell (gx, gy)."""
    offset = sum((640 // s) ** 2 for s in (8, 16, 32) if s < stride)
    row = offset + gy * (640 // stride) + gx
    raw[0, row, :4] = [0.5, 0.5, math.log(box[0] / stride), math.log(box[1] / stride)]
    raw[0, row, 4:6] = [math.sqrt(score), math.sqrt(score)]  # objectness * class prob = score


def test_yolox_output_decodes_to_image_boxes_after_nms() -> None:
    raw = np.zeros((1, 8400, 6), np.float32)
    _cell(raw, 32, gx=10, gy=5, box=(128, 64), score=0.81)  # centre (336, 176) in the 640 input
    _cell(raw, 16, gx=21, gy=11, box=(128, 64), score=0.60)  # near-duplicate of the same plate

    boxes = decode(raw, input_size=640, ratio=0.5, conf=0.5)  # input was a 1280x720 frame

    assert len(boxes) == 1
    assert boxes[0].bbox == (544, 288, 256, 128)
    assert boxes[0].conf == pytest.approx(0.81)

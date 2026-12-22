import cv2
import numpy as np
from helpers import ANPR_CFG

from spbe_edge.config import AnprConfig
from spbe_edge.devices.base import Image
from spbe_edge.vision.anpr.base import PlateBox
from spbe_edge.vision.anpr.fakes import FakeDetector
from spbe_edge.vision.anpr.number_row import number_row
from spbe_edge.vision.anpr.pipeline import read_frame

FONT = cv2.FONT_HERSHEY_SIMPLEX
BOX_H = 200


def plate_box(tilt_deg: float = 0.0, ink: int = 0, paper: int = 255) -> Image:
    """A synthetic detector box: grey bumper, a yellow lamp, a plate with a big number row and a
    small expiry row under it, turned by tilt_deg."""
    img = np.full((BOX_H, 520, 3), 150, np.uint8)
    cv2.circle(img, (40, 100), 30, (0, 200, 255), -1)
    cv2.rectangle(img, (110, 40), (470, 170), (paper,) * 3, -1)
    cv2.putText(img, "B 1234 XY", (125, 115), FONT, 2.0, (ink,) * 3, 5)
    cv2.putText(img, "03.30", (250, 155), FONT, 0.8, (ink,) * 3, 2)
    turn = cv2.getRotationMatrix2D((260, 100), tilt_deg, 1.0)
    tilted = cv2.warpAffine(img, turn, (520, BOX_H), borderValue=(150, 150, 150))
    return np.asarray(tilted, np.uint8)


def ink_slope(row: Image) -> float:
    """The slope of the line through the centres of the dark blobs in the row."""
    gray = cv2.cvtColor(row, cv2.COLOR_BGR2GRAY)
    _, bw = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV | cv2.THRESH_OTSU)
    stats = cv2.connectedComponentsWithStats(bw)[2][1:]
    stats = stats[stats[:, 3] >= 0.5 * stats[:, 3].max()]
    cx, cy = stats[:, 0] + stats[:, 2] / 2, stats[:, 1] + stats[:, 3] / 2
    return float(np.polyfit(cx, cy, 1)[0])


def test_the_number_row_is_cut_out_without_the_lamp_and_the_expiry_row() -> None:
    row = number_row(plate_box())

    assert row is not None
    assert row.shape[0] < 0.5 * BOX_H  # only the big row, not the expiry under it
    assert 300 <= row.shape[1] < 450  # the whole number row, not the lamp beside the plate


def test_a_tilted_plate_comes_back_level() -> None:
    row = number_row(plate_box(tilt_deg=8))

    assert row is not None and abs(ink_slope(row)) < 0.03


def test_white_characters_on_a_black_plate_are_found_too() -> None:
    row = number_row(plate_box(ink=255, paper=0))

    assert row is not None and row.shape[0] < 0.5 * BOX_H


def test_letters_run_together_stay_in_the_row() -> None:
    img = np.full((60, 480, 3), 245, np.uint8)
    cv2.putText(img, "B 9123 KXA", (20, 48), cv2.FONT_HERSHEY_DUPLEX, 1.6, (20, 20, 20), 5)
    (text_w, _), _ = cv2.getTextSize("B 9123 KXA", cv2.FONT_HERSHEY_DUPLEX, 1.6, 5)

    row = number_row(img)

    assert row is not None and row.shape[1] >= text_w  # "KXA" is one blob, still inside the cut


def test_a_frame_edge_taller_than_the_letters_does_not_set_the_row() -> None:
    img = np.full((116, 448, 3), 235, np.uint8)
    cv2.putText(img, "L 1308 DNJ", (120, 70), FONT, 1.3, (20, 20, 20), 3)
    cv2.rectangle(img, (350, 30), (362, 100), (20, 20, 20), -1)  # the plate frame's side, 70 px

    row = number_row(img)

    assert row is not None and row.shape[1] > 200  # the letters' row, not the frame's edge


def test_no_row_of_characters_gives_none() -> None:
    assert number_row(np.full((120, 300, 3), 200, np.uint8)) is None
    assert number_row(np.zeros((4, 4, 3), np.uint8)) is None


class OcrOnRowOnly:
    """Reads the plate on a crop as short as a number row, garbage on the whole box."""

    def read(self, crop: Image) -> tuple[str, float]:
        return ("B 1234 XY", 0.9) if crop.shape[0] < 0.5 * BOX_H else ("DOUTH", 0.4)


class OcrOnBoxOnly:
    """Misreads the number row, reads the plate on the whole box."""

    def read(self, crop: Image) -> tuple[str, float]:
        return ("B 1234 XY", 0.9) if crop.shape[0] == BOX_H else ("8", 0.9)


def frame_reading(ocr: OcrOnRowOnly | OcrOnBoxOnly, cfg: AnprConfig = ANPR_CFG) -> str | None:
    frame = np.full((400, 800, 3), 150, np.uint8)
    frame[100 : 100 + BOX_H, 100:620] = plate_box(tilt_deg=6)
    r = read_frame(frame, FakeDetector([PlateBox((100, 100, 520, BOX_H), 0.9)]), ocr, cfg)
    return None if r is None else r.plate.display


def test_the_frame_reads_the_number_row_first() -> None:
    assert frame_reading(OcrOnRowOnly()) == "B 1234 XY"


def test_the_whole_box_is_still_read_when_the_row_misreads() -> None:
    assert frame_reading(OcrOnBoxOnly()) == "B 1234 XY"


def test_read_frame_reads_only_the_tallest_boxes() -> None:
    """Each box costs ~1 s of OCR on the Celeron: the shorter lines (OSD, signs) are not read."""
    from spbe_edge.vision.anpr import pipeline
    from spbe_edge.vision.anpr.base import PlateBox
    from spbe_edge.vision.anpr.fakes import FakeDetector

    class CountingOcr:
        calls = 0

        def read(self, crop: object) -> tuple[str, float]:
            self.calls += 1
            return "CAMERA 01", 0.99

    boxes = [PlateBox((0, 0, 50, 10 + i), 0.9) for i in range(6)]
    ocr = CountingOcr()
    img = np.zeros((40, 60, 3), np.uint8)
    assert pipeline.read_frame(img, FakeDetector(boxes), ocr, ANPR_CFG) is None
    assert ocr.calls <= 2 * pipeline.MAX_BOXES  # the number row, then the whole box


def test_boxes_that_cannot_hold_a_plate_take_no_ocr_slot() -> None:
    class Ocr:
        seen: list[tuple[int, int]] = []

        def read(self, crop: Image) -> tuple[str, float]:
            self.seen.append(crop.shape[:2])
            return ("B 2590 UZB", 0.95) if crop.shape[:2] == (40, 160) else ("X", 0.95)

    img = np.zeros((300, 400, 3), np.uint8)
    boxes = [
        PlateBox((0, 0, 60, 120), 0.9),  # a tall logo or lone glyph: taller than any plate line
        PlateBox((100, 0, 100, 9), 0.9),  # a sliver too short to read
        PlateBox((200, 200, 160, 40), 0.9),  # the plate line
    ]
    ocr = Ocr()

    r = read_frame(img, FakeDetector(boxes), ocr, ANPR_CFG)

    assert r is not None and r.plate.key == "B2590UZB"
    assert all(h < 100 for h, _ in ocr.seen)  # the logo was never read

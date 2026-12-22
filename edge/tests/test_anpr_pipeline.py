import numpy as np
from helpers import ANPR_CFG as CFG
from helpers import ListSource

from spbe_edge.devices.base import Image
from spbe_edge.vision.anpr.base import PlateBox
from spbe_edge.vision.anpr.fakes import FakeDetector, FakeOcr
from spbe_edge.vision.anpr.pipeline import read_plate

PLATE_BOX = [PlateBox((10, 10, 100, 40), 0.9)]


def frames(n: int) -> ListSource:
    return ListSource([np.full((120, 160, 3), i, np.uint8) for i in range(n)])


async def test_most_frequent_plate_after_normalization_wins() -> None:
    reads = [("B 9123 KXA", 0.9), ("B 9I23 KXA", 0.9), ("B 9124 KXA", 0.9), ("B9123KXA", 0.9)]
    ocr = FakeOcr([*reads, ("B 9124 KXA", 0.9)])

    r = await read_plate(frames(5), FakeDetector(PLATE_BOX), ocr, CFG)

    assert r is not None
    assert (r.plate, r.key, r.votes) == ("B 9123 KXA", "B9123KXA", 3)


async def test_tie_goes_to_the_most_confident_reading() -> None:
    cfg = CFG.model_copy(update={"vote_frames": 2})
    ocr = FakeOcr([("B 1 A", 0.7), ("B 2 A", 0.9)])

    r = await read_plate(frames(2), FakeDetector(PLATE_BOX), ocr, cfg)

    assert r is not None and (r.plate, r.conf, r.votes) == ("B 2 A", 0.9, 1)


async def test_frames_cut_short_back_the_longer_read() -> None:
    # the plate drives into the picture: the first frames miss the series letters
    reads = [("D 8783", 0.97), ("D 8783", 0.95), ("D 8783 F", 0.9), ("D 8783 FW", 0.9)]
    ocr = FakeOcr([*reads, ("D 8783 FW", 0.85)])

    r = await read_plate(frames(5), FakeDetector(PLATE_BOX), ocr, CFG)

    assert r is not None and (r.plate, r.votes, r.conf) == ("D 8783 FW", 5, 0.9)


async def test_a_letter_one_frame_adds_is_left_out() -> None:
    reads = [("D 8783 FW", 0.9), ("D 8783 FWX", 0.99), ("D 8783 FW", 0.9), ("D 8783 FH", 0.9)]
    cfg = CFG.model_copy(update={"vote_frames": 5})
    ocr = FakeOcr([*reads, ("D 8783 W", 0.9)])  # "W" alone is no start of "FW": no vote for it

    r = await read_plate(frames(5), FakeDetector(PLATE_BOX), ocr, cfg)

    assert r is not None and (r.plate, r.votes) == ("D 8783 FW", 3)


async def test_low_confidence_text_and_words_do_not_vote() -> None:
    reads = [("B 9124 KXA", 0.55), ("SOLAR", 0.99), ("B 9123 KXA", 0.95), ("TOTAL", 0.9)]
    ocr = FakeOcr([*reads, ("B 9124 KXA", 0.4)])

    r = await read_plate(frames(5), FakeDetector(PLATE_BOX), ocr, CFG)

    assert r is not None and (r.plate, r.votes, r.raw_text) == ("B 9123 KXA", 1, "B 9123 KXA")


async def test_boxes_under_the_detector_threshold_are_not_read() -> None:
    weak_box = FakeDetector([PlateBox((10, 10, 100, 40), 0.3)])

    assert await read_plate(frames(5), weak_box, FakeOcr([("B 9123 KXA", 0.95)]), CFG) is None


async def test_no_plate_in_view_returns_none() -> None:
    assert await read_plate(frames(5), FakeDetector([]), FakeOcr([("B 1 A", 0.9)]), CFG) is None


class OcrByHeight:
    """Plate text in the tall box; in the short one an expiry date, plate-shaped as 'O 827'."""

    def read(self, crop: Image) -> tuple[str, float]:
        return ("B 9123 KXA", 0.90) if crop.shape[0] >= 40 else ("08.27", 0.99)


async def test_the_tallest_text_line_is_taken_as_the_plate() -> None:
    boxes = [PlateBox((10, 60, 60, 20), 0.95), PlateBox((10, 10, 120, 40), 0.9)]

    r = await read_plate(frames(5), FakeDetector(boxes), OcrByHeight(), CFG)

    assert r is not None and r.plate == "B 9123 KXA"

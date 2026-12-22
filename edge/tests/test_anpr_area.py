"""The camera's read area (vision/anpr/area.py): the detector sees only that part of the frame and
its boxes come back in the whole frame's pixels."""

import numpy as np
import pytest
from pydantic import ValidationError

from spbe_edge.devices.base import Image
from spbe_edge.vision.anpr.area import ReadArea, within
from spbe_edge.vision.anpr.base import PlateBox
from spbe_edge.vision.anpr.fakes import FakeDetector


class SeenDetector:
    """One box at (5, 6) of whatever it is shown; keeps what it saw."""

    def __init__(self) -> None:
        self.seen: list[Image] = []

    def detect(self, img: Image) -> list[PlateBox]:
        self.seen.append(img)
        return [PlateBox((5, 6, 30, 10), 0.8)]


def test_the_detector_sees_the_area_only_and_its_boxes_land_in_the_whole_frame() -> None:
    frame = np.zeros((200, 400, 3), np.uint8)
    frame[100:200, 200:400] = 255  # the bottom-right quarter
    inner = SeenDetector()

    boxes = within(inner, ReadArea(x=0.5, y=0.5, w=0.5, h=0.5)).detect(frame)

    assert inner.seen[0].shape == (100, 200, 3) and inner.seen[0].min() == 255
    assert boxes == [PlateBox((205, 106, 30, 10), 0.8)]


def test_a_big_frame_s_area_is_shrunk_by_its_own_longer_side() -> None:
    frame = np.zeros((1080, 1920, 3), np.uint8)  # the gate camera: shrunk to 736 wide whole
    inner = SeenDetector()

    boxes = within(inner, ReadArea(x=0, y=0.5, w=1, h=0.5)).detect(frame)

    assert inner.seen[0].shape == (207, 736, 3)  # full width: the whole frame's scale, 736/1920
    assert boxes == [PlateBox((13, 556, 78, 26), 0.8)]  # (5, 6, 30, 10) back in frame pixels


def test_a_narrow_area_keeps_more_of_its_pixels_so_a_small_plate_stays_findable() -> None:
    frame = np.zeros((1440, 2560, 3), np.uint8)
    inner = SeenDetector()

    boxes = within(inner, ReadArea(x=0.25, y=0.4, w=0.5, h=0.6)).detect(frame)

    assert inner.seen[0].shape == (497, 736, 3)  # 1280x864 at 736/1280, twice 736/2560
    assert boxes == [PlateBox((649, 586, 52, 17), 0.8)]  # (5, 6, 30, 10) back in frame pixels


def test_a_small_area_is_never_enlarged() -> None:
    frame = np.zeros((1440, 2560, 3), np.uint8)
    inner = SeenDetector()

    within(inner, ReadArea(x=0, y=0, w=0.2, h=0.2)).detect(frame)

    assert inner.seen[0].shape == (288, 512, 3)


def test_no_area_keeps_the_detector_as_it_is() -> None:
    detector = FakeDetector([])

    assert within(detector, None) is detector


@pytest.mark.parametrize(
    "area",
    [
        {"x": 0.6, "y": 0, "w": 0.5, "h": 1},  # runs past the right edge
        {"x": 0, "y": 0.9, "w": 1, "h": 0.2},  # past the bottom
        {"x": 0, "y": 0, "w": 0.01, "h": 1},  # a sliver no plate fits in
        {"x": -0.1, "y": 0, "w": 0.5, "h": 0.5},
        {"x": 0, "y": 0, "w": 1},
    ],
)
def test_an_area_outside_the_frame_or_too_thin_is_refused(area: dict[str, float]) -> None:
    with pytest.raises(ValidationError):
        ReadArea.model_validate(area)


def test_the_whole_frame_is_a_valid_area() -> None:
    assert ReadArea(x=0, y=0, w=1, h=1).pixels(1920, 1080) == (0, 0, 1920, 1080)

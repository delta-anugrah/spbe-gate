import numpy as np

from spbe_edge.devices.base import Image
from spbe_edge.vision.anpr.base import PlateBox
from spbe_edge.vision.anpr.capture import PlateCaptures
from spbe_edge.vision.anpr.pipeline import FrameReading
from spbe_edge.vision.anpr.plate_rules import normalize


def reading(text: str) -> FrameReading:
    plate = normalize(text)
    assert plate is not None
    return FrameReading(plate, 0.9, text, PlateBox((10, 10, 100, 40), 0.9))


def frame(i: int) -> Image:
    return np.full((120, 160, 3), i, np.uint8)


def test_a_plate_read_in_two_of_three_frames_becomes_the_capture() -> None:
    c = PlateCaptures()

    c.offer("cam", frame(1), reading("B 9123 KXA"))
    assert c.latest("cam") is None  # one frame could be a misread
    c.offer("cam", frame(2), None)
    c.offer("cam", frame(3), reading("B 9123 KXA"))

    cap = c.latest("cam")
    assert cap is not None and cap.reading.plate.key == "B9123KXA" and cap.frame[0, 0, 0] == 3


def test_the_picture_stays_while_the_plate_stays_even_past_a_misread() -> None:
    c = PlateCaptures()
    for i in (1, 2):
        c.offer("cam", frame(i), reading("B 9123 KXA"))
    first = c.latest("cam")

    for i, text in enumerate(["B 9123 KXA", "B 9128 KXA", "B 9123 KXA"], start=3):
        c.offer("cam", frame(i), reading(text))

    assert first is not None and c.latest("cam") is first


def test_a_read_missing_the_last_letter_is_the_same_plate_and_a_complete_one_wins() -> None:
    c = PlateCaptures()
    for i in (1, 2):
        c.offer("cam", frame(i), reading("N 8764 B"))  # the OCR missed the "I"
    for i in (3, 4):
        c.offer("cam", frame(i), reading("N 8764 BI"))
    complete = c.latest("cam")

    for i in (5, 6):
        c.offer("cam", frame(i), reading("N 8764 B"))

    assert complete is not None and complete.reading.plate.key == "N8764BI"
    assert c.latest("cam") is complete  # no flip back to the shorter read


def test_a_different_plate_replaces_the_capture() -> None:
    c = PlateCaptures()
    for i in (1, 2):
        c.offer("cam", frame(i), reading("B 9123 KXA"))

    for i in (3, 4):
        c.offer("cam", frame(i), reading("N 8659 BD"))

    cap = c.latest("cam")
    assert cap is not None and cap.reading.plate.key == "N8659BD" and cap.frame[0, 0, 0] == 4
    assert c.latest("other camera") is None


def test_every_analysis_is_a_scan_even_without_a_plate() -> None:
    c = PlateCaptures()
    assert c.scan("cam") is None

    c.offer("cam", frame(1), None, texts=3)
    first = c.scan("cam")
    assert first is not None and (first.texts, first.plate) == (3, None)

    c.offer("cam", frame(2), reading("B 9123 KXA"), texts=1)
    s = c.scan("cam")
    assert s is not None and (s.texts, s.plate) == (1, "B 9123 KXA") and s.at >= first.at
    assert c.latest("cam") is None  # a scan is not a capture: still one frame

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


def test_one_read_becomes_the_capture_at_once() -> None:
    c = PlateCaptures()

    c.offer("cam", frame(1), reading("B 9123 KXA"))

    cap = c.latest("cam")
    assert cap is not None and cap.reading.plate.key == "B9123KXA" and cap.frame[0, 0, 0] == 1
    assert c.latest("other camera") is None


def test_every_read_replaces_the_capture_misreads_included() -> None:
    c = PlateCaptures()
    for i, text in enumerate(["B 9123 KXA", "B 9128 KXA", "N 8764 B"], start=1):
        c.offer("cam", frame(i), reading(text))

        cap = c.latest("cam")
        assert cap is not None and cap.reading.raw_text == text and cap.frame[0, 0, 0] == i


def test_a_frame_without_a_plate_keeps_the_last_capture() -> None:
    c = PlateCaptures()
    c.offer("cam", frame(1), reading("B 9123 KXA"))
    first = c.latest("cam")

    c.offer("cam", frame(2), None, texts=2)

    assert first is not None and c.latest("cam") is first


def test_every_analysis_is_a_scan_even_without_a_plate() -> None:
    c = PlateCaptures()
    assert c.scan("cam") is None

    c.offer("cam", frame(1), None, texts=3)
    first = c.scan("cam")
    assert first is not None and (first.texts, first.plate) == (3, None)
    assert c.latest("cam") is None

    c.offer("cam", frame(2), reading("B 9123 KXA"), texts=1)
    s = c.scan("cam")
    assert s is not None and (s.texts, s.plate) == (1, "B 9123 KXA") and s.at >= first.at

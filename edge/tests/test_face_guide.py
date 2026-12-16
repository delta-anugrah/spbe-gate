"""The head turns of a guided enrollment: in the order asked, measured from the crew's own front,
the front again between two turns, by the face just photographed. A photo turned in front of the
camera never makes one."""

import numpy as np
import pytest
from helpers import FACE_CFG, Scripted, face_box, textured

from spbe_edge.vision.face.base import FaceBox, Image
from spbe_edge.vision.face.guide import Challenge, look, random_turns

A, B = (1.0, 0.0, 0.0), (0.0, 1.0, 0.0)
PHOTOGRAPHED = [np.array(A, np.float32)]


class Far(Scripted):
    """A face narrower than min_face_px."""

    def detect(self, img: Image) -> list[FaceBox]:
        return [face_box(w=60)]


def test_turns_count_in_the_order_asked_with_the_front_between() -> None:
    c = Challenge(("LEFT", "RIGHT"), front_yaw=0.0)

    for yaw in (0.0, 30.0, -30.0):  # right after the left turn: not back to the front yet
        assert c.see(yaw)
    assert c.step == "RIGHT"
    for yaw in (2.0, -30.0):
        assert c.see(yaw)
    assert c.step is None


def test_turning_the_wrong_way_fails() -> None:
    c = Challenge(("LEFT", "RIGHT"), front_yaw=0.0)

    assert c.see(0.0)
    assert not c.see(-25.0)


def test_a_turn_is_measured_from_the_crews_own_front() -> None:
    c = Challenge(("RIGHT",), front_yaw=12.0)  # the camera a little to one side

    for yaw in (12.0, 0.0):  # 12° from the front: not a turn yet
        assert c.see(yaw)
    assert c.step == "RIGHT"
    assert c.see(-10.0)
    assert c.step is None


def test_a_photo_turned_in_front_of_the_camera_never_makes_a_turn() -> None:
    # Pointing'04: a flat photo turned 15-45° moved the yaw 2-8.5° from its front, a head 45°
    c = Challenge(("LEFT", "RIGHT"), front_yaw=-4.0)

    for yaw in (-4.0, -6.3, -7.8, -9.1, -1.1, 1.5, 4.6):
        assert c.see(yaw)
    assert c.step == "LEFT"


def test_both_turns_are_asked_in_a_random_order() -> None:
    assert {random_turns() for _ in range(50)} == {("LEFT", "RIGHT"), ("RIGHT", "LEFT")}


@pytest.mark.parametrize(
    ("engine", "problem"),
    [
        (Scripted({0: (0, A, 0.9)}), "NO_FACE"),
        (Far({0: (1, A, 0.9)}), "TOO_SMALL"),
        (Scripted({0: (1, B, 0.9)}), "NOT_SAME_FACE"),
    ],
)
def test_a_frame_of_the_turns_must_show_the_face_photographed(
    engine: Scripted, problem: str
) -> None:
    assert look(textured(), PHOTOGRAPHED, FACE_CFG, engine.engine())[0] == problem


def test_a_turned_face_counts_without_liveness_and_says_how_far_it_turned() -> None:
    engine = Scripted({0: (1, A, 0.1)}, turns={0: 0.4}).engine()  # MiniFASNet scores turns low

    problem, yaw = look(textured(), PHOTOGRAPHED, FACE_CFG, engine)

    assert problem is None and yaw == pytest.approx(38.66, abs=0.01)  # to the crew's left

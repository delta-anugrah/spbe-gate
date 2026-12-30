import cv2
import numpy as np
import pytest
from helpers import FACE_CFG, face_box, flat, shaken, textured

from spbe_edge.vision.face.quality import check_quality, estimate_yaw


def test_sharp_frontal_well_lit_face_passes() -> None:
    q = check_quality(textured(), face_box(), FACE_CFG)

    assert q.ok and q.reason is None


def test_face_narrower_than_min_face_px_is_rejected() -> None:
    assert check_quality(textured(), face_box(w=60), FACE_CFG).reason == "TOO_SMALL"


@pytest.mark.parametrize(("nose_dx", "yaw"), [(0.0, 0.0), (0.25, 26.565), (-0.25, -26.565)])
def test_yaw_is_estimated_from_nose_offset_between_the_eyes(nose_dx: float, yaw: float) -> None:
    # the nose to the picture's right: the face turned to its own left, a positive yaw
    assert estimate_yaw(face_box(nose_dx=nose_dx).landmarks) == pytest.approx(yaw, abs=0.01)


def test_turned_head_is_rejected_but_slight_turn_is_fine() -> None:
    assert check_quality(textured(), face_box(nose_dx=0.4), FACE_CFG).reason == "YAW"
    assert check_quality(textured(), face_box(nose_dx=0.1), FACE_CFG).ok


def test_blurry_face_is_rejected() -> None:
    assert check_quality(flat(), face_box(), FACE_CFG).reason == "BLUR"


def test_face_close_to_the_camera_is_not_rejected_as_blur() -> None:
    far = np.asarray(cv2.GaussianBlur(textured(), (0, 0), 0.7), np.uint8)  # a slightly soft webcam
    near = np.asarray(cv2.resize(far, None, fx=2, fy=2), np.uint8)  # the same face 2x closer

    assert check_quality(far, face_box(w=112), FACE_CFG).ok
    assert check_quality(near, face_box(x=100, y=100, w=224), FACE_CFG).ok


@pytest.mark.parametrize(("low", "high", "reason"), [(0, 40, "DARK"), (215, 256, "BRIGHT")])
def test_too_dark_or_too_bright_face_is_rejected(low: int, high: int, reason: str) -> None:
    assert check_quality(textured(low, high), face_box(), FACE_CFG).reason == reason


def test_a_shaken_face_may_vote_at_the_gate_but_never_becomes_a_template() -> None:
    q = check_quality(shaken(), face_box(), FACE_CFG)

    assert q.ok and q.enroll_reason == "BLUR"
    assert check_quality(textured(), face_box(), FACE_CFG).enroll_reason is None

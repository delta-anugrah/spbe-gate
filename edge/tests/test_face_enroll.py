import numpy as np
import pytest
from helpers import FACE_CFG, Scripted, flat, shaken, textured

from spbe_edge.vision.face.base import Image
from spbe_edge.vision.face.enroll import EnrollError, enroll, registered_as

GOOD = {1: (1, (3.0, 4.0, 0.0), 0.95)}


def test_each_good_photo_becomes_a_normalized_template() -> None:
    photos = [textured(tag=1, seed=i) for i in range(3)]

    templates = enroll(photos, Scripted(GOOD).engine(), FACE_CFG)

    assert len(templates) == 3
    np.testing.assert_allclose(templates[0].embedding, [0.6, 0.8, 0.0], rtol=1e-6)


@pytest.mark.parametrize("count", [2, 6])
def test_enrollment_needs_three_to_five_photos(count: int) -> None:
    with pytest.raises(EnrollError) as e:
        enroll([textured(tag=1)] * count, Scripted(GOOD).engine(), FACE_CFG)

    assert e.value.reason == "PHOTO_COUNT"


@pytest.mark.parametrize(
    ("bad_photo", "script", "reason"),
    [
        (textured(tag=2), {2: (0, (1.0, 0.0, 0.0), 0.95)}, "NO_FACE"),
        (textured(tag=2), {2: (2, (1.0, 0.0, 0.0), 0.95)}, "MULTIPLE_FACES"),
        (flat(tag=2), {2: (1, (1.0, 0.0, 0.0), 0.95)}, "BLUR"),
        (shaken(tag=2), {2: (1, (3.0, 4.0, 0.0), 0.95)}, "BLUR"),
        (textured(tag=2), {2: (1, (1.0, 0.0, 0.0), 0.3)}, "NOT_LIVE"),
        (textured(tag=2), {2: (1, (0.0, 0.0, 1.0), 0.95)}, "NOT_SAME_FACE"),
    ],
    ids=["no-face", "two-faces", "blurry", "shaken", "spoof", "another-person"],
)
def test_every_photo_must_pass_detection_quality_and_liveness(
    bad_photo: Image, script: dict[int, tuple[int, tuple[float, ...], float]], reason: str
) -> None:
    photos = [textured(tag=1), bad_photo, textured(tag=1, seed=2)]

    with pytest.raises(EnrollError) as e:
        enroll(photos, Scripted(GOOD | script).engine(), FACE_CFG)

    assert (e.value.reason, e.value.photo) == (reason, 2)


def test_an_odd_first_photo_is_the_one_named_not_the_good_ones_after_it() -> None:
    photos = [textured(tag=2), textured(tag=1), textured(tag=1, seed=2)]
    other = {2: (1, (0.0, 0.0, 1.0), 0.95)}

    with pytest.raises(EnrollError) as e:
        enroll(photos, Scripted(GOOD | other).engine(), FACE_CFG)

    assert (e.value.reason, e.value.photo) == ("NOT_SAME_FACE", 1)


def test_a_face_is_the_crews_whose_templates_most_photos_match() -> None:
    crews = {"far": [np.array([0.5, 0.0])], "near": [np.array([0.0, 1.0]), np.array([0.9, 0.0])]}
    odd, like = np.array([-1.0, 0.0]), np.array([1.0, 0.0])

    assert registered_as([like, like, odd], crews, 0.4) == "near"
    assert registered_as([like, odd, odd], crews, 0.4) is None
    assert registered_as([like], {}, 0.4) is None

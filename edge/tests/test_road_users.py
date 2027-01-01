"""What the pictures of a loop passing say (spbe_edge/vision/road_users.py), with a drawn model:
the real one is not in the repository."""

from typing import Any

import numpy as np
import pytest

from spbe_edge.vision.anpr import yolox
from spbe_edge.vision.road_users import RoadUsers, Shares, who


class Session:
    """One box of 208 x 104 at the picture's top left for each class, all that YOLOX gives."""

    def __init__(self, scores: dict[int, float]) -> None:
        self.raw = np.zeros((1, 52 * 52 + 26 * 26 + 13 * 13, 85), np.float32)
        for i, (kind, score) in enumerate(scores.items()):
            # cells of the first grid, 8 pixels wide: the centre is put back on (104, 52)
            self.raw[0, i, :5] = 104 / 8 - i, 52 / 8, np.log(208 / 8), np.log(104 / 8), 1
            self.raw[0, i, 5 + kind] = score

    def get_inputs(self) -> list[Any]:
        return [type("Input", (), {"name": "images"})]

    def run(self, _: None, feed: dict[str, Any]) -> list[Any]:
        assert feed["images"].shape == (1, 3, 416, 416)
        return [self.raw]


def test_it_tells_the_kinds_and_their_share(monkeypatch: pytest.MonkeyPatch, tmp_path: Any) -> None:
    # a truck, a person, a motorcycle it doubts, and a dog
    session = Session({7: 0.9, 0: 0.8, 3: 0.2, 16: 0.9})
    monkeypatch.setattr(yolox, "session", lambda _: session)
    said = RoadUsers(tmp_path).look(np.zeros((416, 416, 3), np.uint8))
    assert said == {"VEHICLE": pytest.approx(0.125), "PERSON": pytest.approx(0.125)}


PERSON: Shares = {"PERSON": 0.4}
BESIDE: Shares = {"PERSON": 0.36}  # a driver beside a truck the model missed: 0.73 changed


@pytest.mark.parametrize(
    ("looks", "want"),
    [
        ([], None),
        ([({}, 0.3)], None),
        ([(PERSON, 0.5)] * 4, "PERSON"),
        ([(PERSON, 0.5), (PERSON, 0.5), ({}, 0.5), ({}, 0.5)], "PERSON"),
        ([(PERSON, 0.5), ({}, 0.5), ({}, 0.5)], None),
        ([(BESIDE, 0.73)] * 4, None),
        ([(PERSON, 0.5)] * 3 + [({"VEHICLE": 0.2}, 0.5)], "VEHICLE"),
        ([({"PERSON": 0.4, "VEHICLE": 0.03}, 0.5)] * 4, "PERSON"),
        ([({"PERSON": 0.2, "MOTORCYCLE": 0.35}, 0.5)] * 2, "MOTORCYCLE"),
    ],
)
def test_who_was_there(looks: list[tuple[Shares, float]], want: str | None) -> None:
    assert who(looks) == want

import os
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from pathlib import Path

import cv2
import numpy as np
import pytest

from spbe_edge.devices.base import Image
from spbe_edge.vehicle_finder import Sighting, find, frames

T0 = datetime(2026, 12, 28, 5, 0, tzinfo=UTC)
Box = tuple[int, int, int, int]  # left, top, right, bottom in a 320 x 180 picture

# the way in: small on the road at the right, larger and to the left, at the post, off at the left
FAR: list[Box] = [(226, 62, 246, 80), (232, 60, 262, 90), (222, 50, 266, 105)]
NEARER: list[Box] = [(130, 20, 270, 160)]
STAND: Box = (0, 0, 240, 180)
OFF: list[Box] = [(0, 0, 130, 180), (0, 20, 44, 180)]
WAY_IN = [*FAR, *NEARER, STAND, *OFF]


def texture(seed: int) -> Image:
    small = np.random.default_rng(seed).integers(0, 256, (45, 80, 3), np.uint8)
    return np.asarray(cv2.resize(small, (320, 180), interpolation=cv2.INTER_CUBIC), np.uint8)


ROAD, TRUCK = texture(1), texture(2)


def picture(*boxes: Box) -> Image:
    out = ROAD.copy()
    for left, top, right, bottom in boxes:
        # the paint moves with the box, so a moving box changes the picture
        paint = np.roll(TRUCK, left - right, axis=1)
        out[top:bottom, left:right] = paint[top:bottom, left:right]
    return out


EMPTY = picture()


def timed(shots: Sequence[Image], start: datetime = T0) -> list[tuple[datetime, Image]]:
    return [(start + timedelta(seconds=i), shot) for i, shot in enumerate(shots)]


def at(second: int) -> datetime:
    return T0 + timedelta(seconds=second)


def test_nothing_for_no_pictures_or_an_empty_road() -> None:
    assert find([]) == []
    assert find(timed([EMPTY] * 60)) == []


def test_entering_and_standing_is_one_in_read_before_it_stands() -> None:
    way = [picture(b) for b in [*FAR, *NEARER, *[STAND] * 43, *OFF]]
    [s] = find(timed([EMPTY] * 60 + way + [EMPTY] * 60))
    assert (s.direction, s.turned_back) == ("IN", False)
    assert (s.start, s.end) == (at(63), at(107))  # the box is large at 63, stands from 64
    assert s.read_to == at(63) and s.read_from == at(57)


def test_leaving_is_one_out_read_after_its_tail() -> None:
    [s] = find(timed([EMPTY] * 10 + [picture(b) for b in reversed(WAY_IN)] + [EMPTY] * 10))
    assert (s.direction, s.turned_back) == ("OUT", False)
    assert s.read_from == at(13)  # the last box touching the left edge is at 12
    assert s.read_to == at(16)


@pytest.mark.parametrize("way", [WAY_IN, WAY_IN[::-1]], ids=["in", "out"])
def test_two_boxes_three_seconds_apart_are_two(way: list[Box]) -> None:
    second = len(way) - 3  # the next one shows while the first is still in the picture
    shots = []
    for i in range(second + len(way)):
        shots.append(
            picture(*[way[k] for k in (i - second, i) if 0 <= k < len(way)]),
        )
    found = find(timed([EMPTY] * 20 + shots + [EMPTY] * 10))
    want = "IN" if way is WAY_IN else "OUT"
    assert [s.direction for s in found] == [want, want]


def test_a_person_is_none() -> None:
    walk = [picture((260 - 10 * i, 60, 285 - 10 * i, 150)) for i in range(20)]
    assert find(timed([EMPTY] * 30 + walk + [EMPTY] * 10)) == []


def test_noise_over_the_whole_picture_is_none() -> None:
    rng = np.random.default_rng(3)
    noise = [np.asarray(rng.integers(0, 256, (180, 320, 3)), np.uint8) for _ in range(20)]
    assert find(timed([EMPTY] * 30 + noise + [EMPTY] * 30)) == []


def test_a_new_scene_is_none_and_vehicles_are_found_again() -> None:
    scene = texture(9)
    night = [scene] * 640
    way = []
    for left, top, right, bottom in WAY_IN:
        shot = scene.copy()
        shot[top:bottom, left:right] = TRUCK[top:bottom, left:right]
        way.append(shot)
    [s] = find(timed([EMPTY] * 601 + night + way + [scene] * 5))
    assert s.direction == "IN" and s.start > at(1241)


def test_darker_light_alone_is_none() -> None:
    dark = np.asarray(EMPTY * 0.6, np.uint8)
    assert find(timed([EMPTY] * 60 + [dark] * 30)) == []


def test_coming_and_going_back_is_turned_back() -> None:
    way = [*FAR, *NEARER, STAND, STAND, *NEARER, *reversed(FAR)]
    [s] = find(timed([EMPTY] * 20 + [picture(b) for b in way] + [EMPTY] * 10))
    assert (s.direction, s.turned_back) == (None, True)
    assert s.read_to == at(23)  # its front showed while it came


def test_still_in_view_at_the_end_has_no_direction() -> None:
    way = [picture(b) for b in [*reversed(OFF), *[STAND] * 5]]
    [s] = find(timed([EMPTY] * 20 + way))
    assert (s.direction, s.turned_back) == (None, False)


def test_a_pause_ends_it() -> None:
    come = timed([EMPTY] * 20 + [picture(b) for b in [*FAR, *NEARER, STAND, STAND]])
    later = timed([EMPTY] * 20, at(300))
    [s] = find(come + later)
    assert s.end == at(25) and s.direction is None


def test_one_across_two_files_is_one(tmp_path: Path) -> None:
    shots = [EMPTY] * 25 + [picture(b) for b in [*FAR, *NEARER, *[STAND] * 4, *OFF]] + [EMPTY] * 25
    cut = 31  # it stands
    pieces = []
    for start, part in ((T0, shots[:cut]), (at(cut), shots[cut:])):
        piece = tmp_path / f"{start:%Y%m%dT%H%M%SZ}.avi"
        out = cv2.VideoWriter(str(piece), cv2.VideoWriter.fourcc(*"MJPG"), 5, (320, 180))
        for shot in part:
            for _ in range(5):
                out.write(shot)
        out.release()
        pieces.append(piece)
    seen = [t for t, _ in frames(pieces, 1)]
    assert seen == [at(i) for i in range(len(shots))]
    [s] = find(frames(pieces, 1))
    assert s.direction == "IN" and s.start < at(cut) < s.end


def test_frames_passes_a_file_that_is_none(tmp_path: Path) -> None:
    broken = tmp_path / "20261228T050000Z.mp4"
    broken.write_bytes(b"cut short")
    assert list(frames([broken, tmp_path / "notes.mp4"], 1)) == []


CLIPS = os.environ.get("SPBE_CLIPS_DIR")
# design section 3: first and last second the plate was read, WIB
PASSINGS = [
    ("12:03:05", "12:03:07", "OUT"),
    ("12:42:00", "12:42:01", "OUT"),
    ("12:57:38", "12:57:40", "IN"),
    ("12:59:04", "12:59:07", "IN"),
    ("13:11:04", "13:11:09", "IN"),
    ("13:34:59", "13:34:59", "OUT"),
    ("13:58:57", "13:58:59", "OUT"),
    ("14:23:24", "14:23:24", "OUT"),
    ("14:42:45", "14:42:45", "OUT"),
]


@pytest.mark.skipif(not CLIPS, reason="SPBE_CLIPS_DIR is not set")
def test_the_clips_of_28_december() -> None:
    def wib(clock: str) -> datetime:
        return datetime.fromisoformat(f"2026-12-28T{clock}+07:00")

    def reads(s: Sighting, first: str, last: str) -> bool:
        return s.read_from <= wib(last) and s.read_to >= wib(first)

    found = find(frames(sorted(Path(CLIPS or "").glob("*.mkv")), 1))
    whole = [s for s in found if s.direction]
    assert [s.direction for s in whole] == [way for *_, way in PASSINGS]
    for s, (first, last, _) in zip(whole, PASSINGS, strict=True):
        assert reads(s, first, last), first
    assert not any(s.turned_back for s in found)
    # the two whose clip ends with the truck in view; the people of 15:03 walk before 15:03:06
    cut = [s for s in found if not s.direction]
    assert len(cut) == 2
    assert wib("12:50:07") < cut[0].start < wib("12:50:10")
    assert wib("15:03:06") <= cut[1].start < wib("15:03:09")

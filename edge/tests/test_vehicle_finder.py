import os
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from pathlib import Path

import cv2
import numpy as np
import numpy.typing as npt
import pytest

from spbe_edge.devices.base import Image
from spbe_edge.recording_clips import small_gray
from spbe_edge.vehicle_finder import LONG, Blind, Sighting, VehicleFinder, find, frames, scan

SECOND = timedelta(seconds=1)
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


def picture(*boxes: Box, truck: Image = TRUCK) -> Image:
    out = ROAD.copy()
    for left, top, right, bottom in boxes:
        # the paint moves with the box, so a moving box changes the picture
        paint = np.roll(truck, left - right, axis=1)
        out[top:bottom, left:right] = paint[top:bottom, left:right]
    return out


EMPTY = picture()


def timed(shots: Sequence[Image], start: datetime = T0) -> list[tuple[datetime, Image]]:
    return [(start + timedelta(seconds=i), shot) for i, shot in enumerate(shots)]


def at(second: int) -> datetime:
    return T0 + timedelta(seconds=second)


def seen(shots: Sequence[Image], start: datetime = T0) -> list[Sighting | Blind]:
    return scan(timed(shots, start))


def ways(found: Sequence[Sighting | Blind]) -> list[str | None]:
    return [s.direction for s in found if isinstance(s, Sighting)]


def blind(found: Sequence[Sighting | Blind], reason: str) -> list[Blind]:
    return [b for b in found if isinstance(b, Blind) and b.reason == reason]


def drive(way: Sequence[Box], stand: int = 5, truck: Image = TRUCK) -> list[Image]:
    """A way in or out, standing at the post for some seconds."""
    boxes = [b for box in way for b in ([box] * stand if box == STAND else [box])]
    return [picture(b, truck=truck) for b in boxes]


IN, OUT = drive(WAY_IN), drive(WAY_IN[::-1])


def test_nothing_is_said_of_no_pictures_and_an_unproved_road() -> None:
    assert scan([]) == []
    # a parked truck would look the same: nothing came and went
    assert seen([EMPTY] * 60) == [Blind(at(0), at(59), "ROAD")]


def test_entering_and_standing_is_one_in_read_before_it_stands() -> None:
    [s] = find(timed([EMPTY] * 60 + drive(WAY_IN, 42) + [EMPTY] * 60))
    assert (s.direction, s.turned_back, s.more) == ("IN", False, False)
    assert (s.start, s.end) == (at(63), at(106))  # large at 63, at the post from 64
    assert (s.read_from, s.read_to) == (at(57), at(63))


def test_leaving_is_one_out_read_after_its_tail() -> None:
    [s] = find(timed([EMPTY] * 10 + drive(WAY_IN[::-1], 1) + [EMPTY] * 10))
    assert (s.direction, s.turned_back, s.more) == ("OUT", False, False)
    assert (s.read_from, s.read_to) == (at(13), at(16))  # it covers the left edge until 12


@pytest.mark.parametrize("phase", [0, 1])
def test_pictures_two_seconds_apart(phase: int) -> None:
    shots = [EMPTY] * 20 + IN + [EMPTY] * 20 + OUT + [EMPTY] * 20
    assert ways(scan(timed(shots)[phase::2])) == ["IN", "OUT"]


def over(first: Sequence[Box], second: Sequence[Box], gap: int) -> list[Image]:
    """The second way starts gap s after the first one's last box; the nearer box in front."""
    later = len(first) + gap
    shots = []
    for i in range(later + len(second)):
        boxes = [w[k] for w, k in ((first, i), (second, i - later)) if 0 <= k < len(w)]
        shots.append(picture(*sorted(boxes, key=lambda b: b[3])))
    return shots


@pytest.mark.parametrize("gap", [0, 1, 2, 3])
@pytest.mark.parametrize("order", ["IN IN", "OUT OUT", "OUT IN", "IN OUT"])
def test_two_vehicles_close_together(order: str, gap: int) -> None:
    way = {"IN": WAY_IN, "OUT": WAY_IN[::-1]}
    first, second = order.split()
    found = find(timed([EMPTY] * 20 + over(way[first], way[second], gap) + [EMPTY] * 20))
    assert not any(s.turned_back for s in found)
    assert [s.direction for s in found] == [first, second]


def test_the_next_one_shows_before_the_first_is_gone() -> None:
    for way, want in ((WAY_IN, "IN"), (WAY_IN[::-1], "OUT")):
        shots = [EMPTY] * 20 + over(way, way, -2) + [EMPTY] * 20
        assert ways(seen(shots)) == [want, want]


@pytest.mark.parametrize("gap", [1, 2, 3])
def test_the_next_one_leaves_while_the_first_is_small_on_the_road(gap: int) -> None:
    """It fills the picture at once, and what is on the road beside it is the one before."""
    away: Box = (240, 40, 285, 95)
    way = [STAND, STAND, *NEARER, *[away] * (3 + gap)]
    shots = [picture(b) for b in way] + [picture(STAND, truck=texture(3))] * 9
    shots += [picture(b, truck=texture(3)) for b in [*NEARER, *reversed(FAR)]]
    first, second = find(timed([EMPTY] * 20 + shots + [EMPTY] * 10))
    assert first.direction == "OUT"
    # where it came from was not seen, so its plate is looked for at both ends
    assert second.direction is None and second.also


def test_a_person_is_nothing() -> None:
    walk = [picture((260 - 10 * i, 60, 285 - 10 * i, 150)) for i in range(20)]
    found = seen([EMPTY] * 30 + walk + [EMPTY] * 10 + IN + [EMPTY] * 10)
    assert ways(found) == ["IN"] and not blind(found, "UNCLEAR")


@pytest.mark.parametrize("width", [80, 100, 120, 150])
@pytest.mark.parametrize("step", [-30, 30])
def test_a_person_near_the_lens_has_no_way(width: int, step: int) -> None:
    lefts = range(320, -width, step) if step < 0 else range(-width, 320, step)
    walk = [picture((max(x, 0), 0, min(x + width, 320), 180)) for x in lefts if x + width > 0]
    found = seen([EMPTY] * 30 + walk + [EMPTY] * 10 + IN + [EMPTY] * 10)
    assert ways(found) == ["IN"]
    [b] = blind(found, "UNCLEAR")
    assert at(30) <= b.start <= b.end < at(30 + len(walk))


Y, X = np.mgrid[0:180, 0:320]


def spot(x: float, y: float, r: float) -> npt.NDArray[np.float64]:
    return np.asarray(np.exp(-((X - x) ** 2 + (Y - y) ** 2) / (2 * r * r))[..., None], np.float64)


@pytest.mark.parametrize("light", ["glare", "beam"])
@pytest.mark.parametrize("seconds", [6, 20])
def test_headlights_on_a_dim_road_have_no_way(light: str, seconds: int) -> None:
    dim = EMPTY * 0.3
    shots = []
    for i in range(seconds):
        p = i / seconds
        if light == "glare":
            lit = dim + 250 * spot(280 - 150 * p, 70, 10 + 50 * p)
        else:
            lit = EMPTY * (0.3 + 0.7 * spot(320 - 320 * p, 120, 70))
        shots.append(np.asarray(np.clip(lit, 0, 255), np.uint8))
    road = [np.asarray(dim, np.uint8)] * 30
    truck = [np.asarray(shot * 0.3, np.uint8) for shot in IN]
    assert ways(seen(road + shots + road + truck + road)) == ["IN"]


def test_a_picture_without_detail_is_blind() -> None:
    dark = [np.asarray(shot * 0.02, np.uint8) for shot in [*[EMPTY] * 10, *IN, *[EMPTY] * 10]]
    found = seen([EMPTY] * 20 + IN + [EMPTY] * 20 + dark + [EMPTY] * 20)
    assert ways(found) == ["IN"]
    start = 40 + len(IN)
    assert blind(found, "DARK") == [Blind(at(start), at(start + len(dark)), "DARK")]


def test_noise_over_the_whole_picture_is_unclear() -> None:
    rng = np.random.default_rng(3)
    noise = [np.asarray(rng.integers(0, 256, (180, 320, 3)), np.uint8) for _ in range(20)]
    found = seen([EMPTY] * 30 + noise + [EMPTY] * 30)
    assert found == [Blind(at(30), at(49), "UNCLEAR")]


def test_darker_light_alone_is_nothing() -> None:
    dark = np.asarray(EMPTY * 0.6, np.uint8)
    found = seen([EMPTY] * 60 + [dark] * 30 + [EMPTY] * 30 + IN + [EMPTY] * 5)
    assert ways(found) == ["IN"] and len(found) == 1


def test_a_rush_from_the_first_picture() -> None:
    """Trucks stand there most of the time and the road shows for 4 s between them."""
    shots, want = [], []
    for i in range(11):
        way = WAY_IN if i % 3 else WAY_IN[::-1]
        shots += drive(way, 60 + 7 * i, texture(10 + i)) + [EMPTY] * 4
        want.append("IN" if i % 3 else "OUT")
    found = seen(shots[20:])  # the first one stands there
    assert ways(found) == want[1:]
    [b] = blind(found, "ROAD")  # the first one went before the road was ever seen
    assert b.start == at(0) and b.end <= at(len(drive(WAY_IN, 60)))


def moved_right(shot: Image) -> Image:
    return np.asarray(np.roll(shot, 12, axis=1), np.uint8)


def test_a_moved_camera_heals_with_traffic_going_on() -> None:
    traffic = []
    for i in range(6):
        way = WAY_IN[::-1] if i % 2 else WAY_IN
        traffic += drive(way, 5, texture(10 + i)) + [EMPTY] * 6
    before = [EMPTY] * 30 + IN + [EMPTY] * 30
    found = seen(before + [moved_right(s) for s in OUT[:6] + [EMPTY] * 6 + traffic])
    assert ways(found) == ["IN", *["IN", "OUT"] * 3]
    [b] = blind(found, "ROAD")  # the one that passed as it moved lies inside
    assert b.start == at(len(before) - 1) and at(len(before) + 5) < b.end < at(len(before) + 12)


def test_a_truck_parked_for_long_is_not_the_road() -> None:
    parked = drive(WAY_IN[::-1], 660)
    for lead in (0, 60):
        found = seen([EMPTY] * lead + parked + [EMPTY] * 10 + IN + [EMPTY] * 10)
        assert ways(found) == ["OUT", "IN"]


def test_a_stream_that_starts_with_a_parked_truck_is_blind_until_it_left() -> None:
    other = texture(3)
    parked = [picture(STAND, truck=other)] * 660 + drive(WAY_IN[::-1], 1, other)[3:]
    found = seen(parked + [EMPTY] * 10 + IN + [EMPTY] * 10)
    assert ways(found) == ["IN"]
    [b] = blind(found, "ROAD")
    assert b.start == at(0) and b.end >= at(661)


def test_coming_near_and_going_back_is_turned_back() -> None:
    near: Box = (60, 0, 310, 180)
    way = [*FAR, *NEARER, near, near, *NEARER, *reversed(FAR)]
    [s] = find(timed([EMPTY] * 20 + [picture(b) for b in way] + [EMPTY] * 10))
    assert (s.direction, s.turned_back, s.more) == (None, True, False)


def test_back_after_it_reached_the_post_is_not_said_to_be_one_vehicle() -> None:
    way = [*FAR, *NEARER, STAND, STAND, *NEARER, *reversed(FAR)]
    [s] = find(timed([EMPTY] * 20 + [picture(b) for b in way] + [EMPTY] * 10))
    assert (s.direction, s.turned_back, s.more) == (None, False, True)
    assert s.read_to == at(23) and s.also and s.also[0] == at(26)  # both ends


def test_still_in_view_at_the_end_has_no_way() -> None:
    lead = [EMPTY] * 10 + IN + [EMPTY] * 10
    found = seen(lead + OUT[:6])
    assert ways(found) == ["IN", None]
    assert blind(found, "ROAD") == [Blind(at(len(lead)), at(len(lead) + 5), "ROAD")]


def test_a_way_taken_back_at_the_end_leaves_both_windows() -> None:
    lead = [EMPTY] * 10 + IN + [EMPTY] * 10
    # the next one is there before the road is back, so the first one's way is not certain
    beside: list[tuple[list[Box], Box]] = [
        (WAY_IN[:-1], (240, 40, 318, 178)),
        (WAY_IN[::-1][:-3], (0, 40, 78, 178)),
    ]
    for way, box in beside:
        stay = picture(box, truck=texture(3))
        [_, s, *_] = find(timed(lead + drive(way) + [stay] * 5))
        assert s.direction is None and s.also
        first, second = sorted([(s.read_from, s.read_to), s.also])
        assert first[0] < s.start <= first[1] <= second[0] <= s.end + SECOND < second[1]


@pytest.mark.parametrize("jump", [300, -20])
def test_a_pause_or_a_clock_stepping_back_ends_it(jump: int) -> None:
    lead = [EMPTY] * 10 + IN + [EMPTY] * 10
    come = lead + IN[:7]
    later = at(len(come) + jump)
    found = scan(timed(come) + timed([EMPTY] * 20 + OUT + [EMPTY] * 5, later))
    assert ways(found) == ["IN", None, "OUT"]
    assert blind(found, "GAP") == ([Blind(at(len(come) - 1), later, "GAP")] if jump > 0 else [])


def test_a_passing_inside_a_pause_leaves_a_trace() -> None:
    shots = timed([EMPTY] * 10 + IN + [EMPTY] * 20 + OUT + [EMPTY] * 20)
    a = 10 + len(IN) + 15
    b = a + len(OUT) + 10
    found = scan(shots[: a + 1] + shots[b:])
    assert ways(found) == ["IN"]
    assert blind(found, "GAP") == [Blind(at(a), at(b), "GAP")]


def test_settled_waits_for_the_road() -> None:
    finder = VehicleFinder()
    shots = [EMPTY] * 10 + IN + [EMPTY] * 10 + OUT[:6]
    settled = []
    for t, shot in timed(shots):
        finder.feed(t, np.asarray(small_gray(shot), np.uint8))
        settled.append(finder.settled)
    assert settled[10 + len(IN) - 3] is None
    assert settled[-1] == at(10 + len(IN) + 10)  # the one in view is still open


def test_a_scene_that_never_comes_back_takes_no_more_memory() -> None:
    finder = VehicleFinder()
    busy = [np.asarray(small_gray(texture(i)), np.uint8) for i in range(20, 24)]
    quiet = [np.asarray(small_gray(shot), np.uint8) for shot in [EMPTY] * 5 + IN + [EMPTY] * 5]
    for i, small in enumerate(quiet + busy * 600):
        finder.feed(at(i), small)
    assert finder.settled == at(len(quiet) - 1)
    assert finder._road and len(finder._road._run) == LONG
    assert finder.end()[-1] == Blind(at(len(quiet) - 1), at(len(quiet) + 2399), "ROAD")


def test_one_across_two_files_is_one(tmp_path: Path) -> None:
    shots = [EMPTY] * 25 + IN + [EMPTY] * 25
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
    assert [t for t, _ in frames(pieces, 1)] == [at(i) for i in range(len(shots))]
    [s] = find(frames(pieces, 1))
    assert s.direction == "IN" and s.start < at(cut) < s.end


def test_frames_logs_a_file_that_gives_no_picture(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    broken = tmp_path / "20261228T050000Z.mp4"
    broken.write_bytes(b"cut short")
    read: dict[Path, float] = {}
    assert list(frames([broken, tmp_path / "notes.mp4"], 1, read)) == []
    assert read == {broken: 0.0}
    assert "20261228T050000Z.mp4: unreadable" in caplog.text
    assert "notes.mp4: its name is not a start time" in caplog.text


@pytest.mark.parametrize("damage", ["none", "cut", "middle"])
def test_frames_tells_how_far_a_fragmented_file_was_read(tmp_path: Path, damage: str) -> None:
    """The recorder's files: their own frame count is that of what is there."""
    made = tmp_path / "made.ismv"  # ffmpeg's fragmented MP4 by its other name
    out = cv2.VideoWriter(str(made), cv2.VideoWriter.fourcc(*"mp4v"), 5, (320, 180))
    for i in range(300):
        out.write(np.roll(ROAD, i // 5, axis=1))
    out.release()
    data = made.read_bytes()
    assert data.count(b"moof") > 10
    half, piece = len(data) // 2, tmp_path / "20261228T050000Z.mp4"
    after = tmp_path / "20261228T050100Z.mp4"
    after.write_bytes(data)
    if damage == "cut":
        data = data[:half]
    elif damage == "middle":
        data = data[:half] + bytes(half // 3) + data[half + half // 3 :]
    piece.write_bytes(data)
    read: dict[Path, float] = {}
    shots = list(frames([piece, after], 1, read))
    assert read[after] == pytest.approx(59.8)
    gaps = blind(scan(shots), "GAP")
    if damage == "none":
        assert read[piece] == pytest.approx(59.8) and not gaps
    else:
        assert 20 < read[piece] < 40
        assert [b.end for b in gaps] == [at(60)] and gaps[0].start <= at(40)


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


Shots = list[tuple[datetime, Image]]


def wib(clock: str) -> datetime:
    return datetime.fromisoformat(f"2026-12-28T{clock}+07:00")


@pytest.fixture(scope="module")
def clips() -> Shots:
    if not CLIPS:
        pytest.skip("SPBE_CLIPS_DIR is not set")
    files = sorted(Path(CLIPS).glob("*.mkv"))
    return [(t, np.asarray(cv2.resize(shot, (320, 180)), np.uint8)) for t, shot in frames(files, 1)]


@pytest.mark.parametrize("step", [slice(None), slice(0, None, 2), slice(1, None, 2)])
def test_the_clips_of_28_december(clips: Shots, step: slice) -> None:
    found = find(clips[step])
    whole = [s for s in found if s.direction]
    assert [s.direction for s in whole] == [way for *_, way in PASSINGS]
    for s, (first, last, _) in zip(whole, PASSINGS, strict=True):
        assert s.read_from < wib(last) + SECOND and s.read_to >= wib(first), first
    assert not any(s.turned_back or s.more for s in whole)
    # the two whose clip ends with the truck in view; the people of 15:03 walk before 15:03:06
    cut = [s for s in found if not s.direction]
    assert len(cut) == 2
    assert wib("12:50:06") < cut[0].start < wib("12:50:10")
    assert wib("15:03:05") <= cut[1].start < wib("15:03:09")


@pytest.mark.parametrize("step", [slice(None), slice(0, None, 2), slice(1, None, 2)])
def test_the_clips_backwards_have_the_other_way(clips: Shots, step: slice) -> None:
    first, last = clips[0][0], clips[-1][0]
    found = find([(first + (last - t), shot) for t, shot in reversed(clips[step])])
    whole = [s for s in reversed(found) if s.direction]
    want = [{"IN": "OUT", "OUT": "IN"}[way] for *_, way in PASSINGS]
    if step.start == 0:  # 2 s apart, one is only given as more than one: 14:23
        assert len(found) == 10 and [s.more for s in found if not s.direction] == [True, False]
        del want[7]
    assert [s.direction for s in whole] == want


def test_the_clips_started_anywhere_give_no_wrong_way(clips: Shots) -> None:
    for k in range(1, 30):
        found = scan(clips[60 * k :])
        want = [p for p in PASSINGS if wib(p[1]) >= clips[60 * k][0]]
        got = [s for s in found if isinstance(s, Sighting) and s.direction]
        for s in got:
            assert any(
                s.direction == way and s.read_from < wib(last) + SECOND and s.read_to >= wib(first)
                for first, last, way in want
            ), (k, s)
        for first, last, _ in want:
            assert any(
                s.read_from < wib(last) + SECOND and s.read_to >= wib(first) for s in got
            ) or any(b.start <= wib(last) and b.end >= wib(first) for b in blind(found, "ROAD")), (
                k,
                first,
            )

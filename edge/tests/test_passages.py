"""The judgement of a vehicle at the gate: did it go through the process, and how was it opened."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

import pytest

from spbe_edge.passages import Around, Raise, Vehicle, Verdict, judge, same_plate, used_up

NOW = datetime(2026, 12, 29, 2, tzinfo=UTC)
VISIT = uuid4()
LOOP_VEHICLE = Vehicle(NOW, NOW + timedelta(seconds=15), frozenset({"loop"}))
CAMERA_VEHICLE = replace(LOOP_VEHICLE, seen_by=frozenset({"camera"}))
PASS = Raise(NOW, "PASS", True, plate="D 8783 FW", visit_id=VISIT, lane="IN-1")
ALLOWED = replace(PASS, allowed=True)
HAND = Raise(NOW, "HAND", True)
SILENT_PASS = replace(PASS, confirmed=False)
SILENT_HAND = replace(HAND, confirmed=False)


@pytest.mark.parametrize(
    ("vehicle", "around", "process", "reason"),
    [
        (LOOP_VEHICLE, Around(edge_gap=True, raises=(PASS,)), "UNKNOWN", "EDGE_GAP"),
        (replace(LOOP_VEHICLE, turned_back=True), Around(raises=(PASS,)), "UNKNOWN", "TURNED_BACK"),
        (replace(LOOP_VEHICLE, plate="B 1 A"), Around(raises=(PASS,)), "UNKNOWN", "PLATE_DIFFERS"),
        (
            replace(LOOP_VEHICLE, tag_plate="B 1 A"),
            Around(raises=(PASS,)),
            "UNKNOWN",
            "PLATE_DIFFERS",
        ),
        (
            replace(LOOP_VEHICLE, plate="D 8783 FW", tag_plate="B 1 A"),
            Around(raises=(PASS,)),
            "UNKNOWN",
            "PLATE_DIFFERS",
        ),
        (LOOP_VEHICLE, Around(raises=(PASS,)), "YES", None),
        (LOOP_VEHICLE, Around(raises=(SILENT_PASS,)), "YES", "RAISE_UNCONFIRMED"),
        # a failed raise is retried: one confirmed one is enough
        (LOOP_VEHICLE, Around(raises=(SILENT_PASS, PASS)), "YES", None),
        (LOOP_VEHICLE, Around(prev_end=NOW - timedelta(seconds=4)), "UNKNOWN", "CLOSE_BEHIND"),
        (LOOP_VEHICLE, Around(prev_end=NOW - timedelta(seconds=5)), "NO", None),
        # a tag nobody registered is still a tag of its own
        (
            replace(LOOP_VEHICLE, seen_by=frozenset({"loop", "tag"}), tag_id="9F3A"),
            Around(prev_end=NOW, prev_marks=frozenset({"D 8783 FW", "0B21"})),
            "NO",
            None,
        ),
        # the barrier turned around for it: maybe the same truck's rear axles
        (LOOP_VEHICLE, Around(reversed_for_it=True), "UNKNOWN", "CLOSE_BEHIND"),
        (replace(LOOP_VEHICLE, plate="B 1 A"), Around(reversed_for_it=True), "NO", None),
        (CAMERA_VEHICLE, Around(), "UNKNOWN", "CAMERA_ONLY"),
        (CAMERA_VEHICLE, Around(camera_trusted=True), "NO", None),
        (LOOP_VEHICLE, Around(), "NO", None),
    ],
)
def test_process(vehicle: Vehicle, around: Around, process: str, reason: str | None) -> None:
    v = judge(vehicle, around)
    assert (v.process, v.reason) == (process, reason)


@pytest.mark.parametrize(
    ("around", "opened_by", "reason"),
    [
        (Around(edge_gap=True, raises=(PASS,)), "UNKNOWN", "EDGE_GAP"),
        (Around(raises=(HAND, PASS), emergency=True), "PASS", None),
        (Around(raises=(HAND,), emergency=True), "EMERGENCY", None),
        (Around(raises=(SILENT_HAND, HAND), arm_may_be_up=True), "HAND", None),
        (Around(raises=(SILENT_HAND,), arm_may_be_up=True), "UNKNOWN", "RAISE_UNCONFIRMED"),
        (Around(arm_may_be_up=True), "UNKNOWN", "ARM_MAY_BE_UP"),
        (Around(), "NOT_APP", None),
    ],
)
def test_opened_by(around: Around, opened_by: str, reason: str | None) -> None:
    v = judge(LOOP_VEHICLE, around)
    assert (v.opened_by, v.reason) == (opened_by, reason)


def test_hand_press_is_not_the_process() -> None:
    assert judge(LOOP_VEHICLE, Around(raises=(HAND, HAND))) == Verdict("NO", "HAND")


def test_no_raise_is_not_our_app() -> None:
    assert judge(LOOP_VEHICLE, Around()) == Verdict("NO", "NOT_APP")


def test_pass_with_a_silent_relay_still_went_through_the_process() -> None:
    v = judge(LOOP_VEHICLE, Around(raises=(replace(PASS, confirmed=False),)))
    assert (v.process, v.opened_by, v.reason) == ("YES", "UNKNOWN", "RAISE_UNCONFIRMED")


def test_allowed_hold_is_marked() -> None:
    assert judge(LOOP_VEHICLE, Around(raises=(ALLOWED,))).allowed


def test_the_pass_gives_the_visit_and_direction() -> None:
    v = judge(LOOP_VEHICLE, Around(raises=(PASS,)))
    assert (v.visit_id, v.direction) == (VISIT, "IN")
    out = judge(LOOP_VEHICLE, Around(raises=(replace(PASS, lane="OUT-1"),)))
    assert out.direction == "OUT"


def test_of_two_passes_the_one_with_its_plate_counts() -> None:
    other = replace(PASS, at=NOW + timedelta(seconds=1), plate="B 1 A", visit_id=uuid4())
    v = judge(replace(LOOP_VEHICLE, plate="D 8783 FH"), Around(raises=(PASS, other)))
    assert (v.process, v.visit_id) == ("YES", VISIT)


def test_another_trucks_pass_gives_no_visit() -> None:
    v = judge(replace(LOOP_VEHICLE, plate="B 1 A"), Around(raises=(ALLOWED,)))
    assert (v.visit_id, v.direction, v.allowed) == (None, None, False)


def test_w_read_as_h_is_the_same_truck() -> None:
    assert same_plate("D 8783 FW", "D 8783 FH")
    assert same_plate("d8783fw", "D 8783 FW")
    assert not same_plate("D 8783 FW", "D 8784 FW")


def test_follower_with_its_own_plate_skipped_the_process() -> None:
    v = replace(LOOP_VEHICLE, plate="D 1 A")
    a = Around(prev_end=v.start - timedelta(seconds=2))
    assert judge(v, a).process == "NO"


def test_camera_alone_with_a_matching_pass_is_yes() -> None:
    assert judge(CAMERA_VEHICLE, Around(raises=(PASS,))).process == "YES"


@pytest.mark.parametrize(
    "mark",
    [
        {"plate": "D 8783 FH"},  # the previous D 8783 FW, its W read as an H
        {"tag_plate": "D 8783 FW", "tag_id": "9F3A"},
        {"tag_id": "9F3A"},
        {"plate": "???"},  # not a plate
    ],
)
def test_the_previous_vehicles_mark_is_not_the_followers(mark: dict[str, Any]) -> None:
    around = Around(prev_end=NOW, prev_marks=frozenset({"D 8783 FW", "9F3A"}))
    v = judge(replace(LOOP_VEHICLE, **mark), around)
    assert (v.process, v.reason) == ("UNKNOWN", "CLOSE_BEHIND")


@pytest.mark.parametrize("late", [PASS, HAND])
def test_a_raise_after_the_vehicle_left_is_not_its_raise(late: Raise) -> None:
    after = replace(late, at=LOOP_VEHICLE.end + timedelta(seconds=1))
    assert judge(LOOP_VEHICLE, Around(raises=(after,))) == Verdict("NO", "NOT_APP")
    assert used_up(LOOP_VEHICLE, [after]) == []


OTHER = replace(PASS, at=NOW + timedelta(seconds=1), plate="B 1 A", visit_id=uuid4())


def test_two_passes_and_nothing_to_choose_by_give_no_visit() -> None:
    v = judge(LOOP_VEHICLE, Around(raises=(ALLOWED, OTHER)))
    assert (v.process, v.visit_id, v.direction, v.allowed) == ("YES", None, "IN", False)
    out = replace(OTHER, lane="OUT-1", allowed=True)
    v = judge(LOOP_VEHICLE, Around(raises=(ALLOWED, out)))
    assert (v.direction, v.allowed) == (None, True)


def test_a_vehicle_uses_up_one_pass_its_own_or_the_oldest() -> None:
    again = replace(PASS, at=NOW + timedelta(seconds=2))
    assert used_up(LOOP_VEHICLE, [OTHER, PASS, again]) == [PASS, again]
    assert used_up(replace(LOOP_VEHICLE, plate="B 1 A"), [PASS, OTHER]) == [OTHER]


def test_the_same_visit_raised_twice_keeps_its_visit() -> None:
    again = replace(ALLOWED, at=NOW + timedelta(seconds=2))
    v = judge(LOOP_VEHICLE, Around(raises=(SILENT_PASS, again)))
    assert (v.visit_id, v.allowed, v.reason) == (VISIT, True, None)


def test_another_trucks_confirmed_pass_does_not_confirm_this_one() -> None:
    v = judge(replace(LOOP_VEHICLE, plate="D 8783 FW"), Around(raises=(SILENT_PASS, OTHER)))
    assert (v.process, v.reason) == ("YES", "RAISE_UNCONFIRMED")


def test_plates_no_rule_knows_are_compared_without_their_punctuation() -> None:
    assert same_plate("RI-1 ", "ri 1")
    assert not same_plate("--", "??")


def test_confirmed_hand_beside_a_silent_pass() -> None:
    v = judge(LOOP_VEHICLE, Around(raises=(SILENT_PASS, HAND)))
    assert (v.process, v.opened_by, v.reason) == ("YES", "HAND", "RAISE_UNCONFIRMED")


def test_a_silent_pass_under_palang_darurat() -> None:
    v = judge(LOOP_VEHICLE, Around(raises=(SILENT_PASS,), emergency=True))
    assert (v.process, v.opened_by, v.reason) == ("YES", "EMERGENCY", "RAISE_UNCONFIRMED")

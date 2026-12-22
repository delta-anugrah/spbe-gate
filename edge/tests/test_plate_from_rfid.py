"""Setelan Gate "Plat dari RFID" (plate_from_rfid, migration 0028; Abel 2026-12-22): a lane IN
goes on as soon as the tag names a vehicle, with no wait for the plate camera and its read ignored
(no ANPR_MISS, no PLATE_RFID_MISMATCH); the screen shows the tag's plate as read."""

from dataclasses import replace

from test_lane_in import SKID, TRUCK, at, lane
from test_voice import controller, said

from spbe_edge.orchestrator.checklist import rows
from spbe_edge.orchestrator.lane_in import LaneIn, State


def tag_only(on: bool) -> tuple[LaneIn, list[str]]:
    g = lane("warn")
    g.rules = replace(g.rules, plate_from_rfid=on)
    g.arrive(at(0))
    clips = said(g.rfid(at(0.3), "E1", SKID))
    return g, clips + said(g.tick(at(11)))  # identify_s gone: no plate came


def test_the_switch_off_waits_then_says_and_shows_the_miss_as_before() -> None:
    g, clips = tag_only(on=False)

    assert clips == ["rfid_valid", "plat_tidak_terbaca"]
    assert g.flags == ["ANPR_MISS"] and not g.plate_from_tag()
    assert rows(g)[0].mark == "override"


def test_the_switch_on_goes_on_with_the_tag_at_once() -> None:
    g = lane("warn")
    g.rules = replace(g.rules, plate_from_rfid=True)
    g.arrive(at(0))

    clips = said(g.rfid(at(0.3), "E1", SKID))

    assert g.state is not State.IDENTIFYING  # no identify_s wait
    assert clips == ["rfid_valid"] and g.flags == [] and g.plate_from_tag()
    assert rows(g)[0].mark == "ok"


def test_the_switch_on_ignores_another_plate_read_before_or_after_the_tag() -> None:
    g = lane("warn")
    g.rules = replace(g.rules, plate_from_rfid=True)
    g.arrive(at(0))
    g.plate(at(0.1), TRUCK.plate, TRUCK)  # the camera reads another truck

    g.rfid(at(0.3), "E1", SKID)
    g.plate(at(0.5), TRUCK.plate, TRUCK)

    assert g.vehicle == SKID and g.flags == [] and g.hold is None


def test_the_snapshot_shows_the_tags_plate_from_rfid() -> None:
    c = controller()
    c.machine, _ = tag_only(on=True)
    snap = c.snapshot()

    assert (snap.plate, snap.plate_source) == (SKID.plate, "RFID")
    assert snap.flags == [] and not snap.plate_reread


def test_the_snapshot_without_the_switch_shows_the_tags_plate_when_none_was_read() -> None:
    c = controller()
    c.machine, _ = tag_only(on=False)
    snap = c.snapshot()

    assert (snap.plate, snap.plate_source) == (SKID.plate, "RFID")
    assert snap.flags == ["ANPR_MISS"] and snap.plate_reread  # still flagged, still re-readable


def test_the_snapshot_without_the_switch_keeps_a_plate_the_camera_read() -> None:
    c = controller()
    g = lane("warn")
    g.arrive(at(0))
    g.plate(at(0.1), SKID.plate, SKID)
    g.rfid(at(0.3), "E1", SKID)
    c.machine = g

    assert c.snapshot().plate_source != "RFID"


def test_no_tag_shows_no_plate() -> None:
    c = controller()
    g = lane("warn")
    g.arrive(at(0))
    c.machine = g

    assert (c.snapshot().plate, c.snapshot().plate_source) == (None, None)

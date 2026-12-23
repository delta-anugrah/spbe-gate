"""Setelan Gate "Plat dari RFID" (plate_from_rfid, migration 0028; Abel 2026-12-22): a lane IN
goes on as soon as the tag names a vehicle, with no wait for the plate camera and its read ignored
(no ANPR_MISS, no PLATE_RFID_MISMATCH); the screen shows the tag's plate as read."""

from dataclasses import replace

from test_lane_in import SKID, TRUCK, at, lane
from test_voice import controller, said, spelled

from spbe_edge.orchestrator.checklist import rows
from spbe_edge.orchestrator.lane_in import LaneIn, State


def tag_only(on: bool) -> tuple[LaneIn, list[str]]:
    g = lane("warn")
    g.rules = replace(g.rules, plate_from_rfid=on)
    g.arrive(at(0))
    clips = said(g.rfid(at(0.3), "E1", SKID))
    return g, clips + said(g.tick(at(11)))  # identify_s gone: no plate came


def test_the_switch_off_waits_then_the_tag_stands_in_unsaid() -> None:
    g, clips = tag_only(on=False)

    # the camera missed: nothing tells it (Abel 2026-12-23)
    assert clips == ["rfid_valid", "plat_valid"]
    assert g.flags == [] and g.plate_from_tag()
    assert rows(g)[0].mark == "ok"


def test_the_switch_on_goes_on_with_the_tag_at_once() -> None:
    g = lane("warn")
    g.rules = replace(g.rules, plate_from_rfid=True)
    g.arrive(at(0))

    clips = said(g.rfid(at(0.3), "E1", SKID))

    assert g.state is not State.IDENTIFYING  # no identify_s wait
    assert clips == ["rfid_valid", "plat_valid"]  # no spelling: no plate was read
    assert g.flags == [] and g.plate_from_tag()
    assert rows(g)[0].mark == "ok"


def test_the_switch_on_ignores_another_plate_read_before_or_after_the_tag() -> None:
    g = lane("warn")
    g.rules = replace(g.rules, plate_from_rfid=True)
    g.arrive(at(0))
    g.plate(at(0.1), TRUCK.plate, TRUCK)  # the camera reads another truck

    g.rfid(at(0.3), "E1", SKID)
    g.plate(at(0.5), TRUCK.plate, TRUCK)

    assert g.vehicle == SKID and g.flags == [] and g.hold is None


def test_the_switch_on_never_spells_a_plate_the_camera_read_first() -> None:
    g = lane("warn")
    g.rules = replace(g.rules, plate_from_rfid=True)
    g.arrive(at(0))

    read, tag = g.plate(at(0.1), SKID.plate, SKID), g.rfid(at(0.3), "E1", SKID)

    assert spelled(read, tag) == []  # Abel 2026-12-22: no spelling at all
    assert said(read, tag) == ["rfid_valid", "plat_valid"]


def test_the_snapshot_shows_the_tags_plate_from_rfid() -> None:
    c = controller()
    c.machine, _ = tag_only(on=True)
    snap = c.snapshot()

    assert (snap.plate, snap.plate_source) == (SKID.plate, "RFID")
    assert snap.flags == [] and not snap.plate_reread


def test_an_unregistered_plate_read_with_a_known_tag_is_never_shown() -> None:
    """The camera misread the plate (it names no vehicle): the tag stands in, no flag, no hold,
    nothing in the checklist, the tag's plate on screen (Abel 2026-12-23)."""
    c = controller()
    g = c.machine = lane("warn")
    g.arrive(at(0))
    clips = said(g.plate(at(0.1), "B 1 XYZ", None), g.rfid(at(0.3), "E1", SKID), g.tick(at(11)))
    snap = c.snapshot()

    assert clips == ["rfid_valid", "plat_valid"]
    assert g.flags == [] and g.hold is None and g.state is State.DOC_CHECK
    assert rows(g)[0].mark == "ok"
    assert (snap.plate, snap.plate_source) == (SKID.plate, "RFID") and snap.flags == []


def test_another_registered_vehicles_plate_is_a_flag_in_warn_mode() -> None:
    """A real PLATE_RFID_MISMATCH stays a security check: warn mode flags it and goes on."""
    g = lane("warn")
    g.arrive(at(0))
    clips = said(g.plate(at(0.1), TRUCK.plate, TRUCK), g.rfid(at(0.3), "E1", SKID), g.tick(at(11)))

    assert clips == ["rfid_tidak_valid", "plat_tidak_terbaca"]
    assert g.flags == ["PLATE_RFID_MISMATCH"] and g.hold is None and g.vehicle == SKID


def test_another_registered_vehicles_plate_holds_with_tag_check() -> None:
    g = lane("warn")
    g.rules = replace(g.rules, tag_check=True)
    g.arrive(at(0))
    g.plate(at(0.1), TRUCK.plate, TRUCK)
    g.rfid(at(0.3), "E1", SKID)
    g.tick(at(11))

    assert g.state is State.HOLD and g.hold == "PLATE_RFID_MISMATCH"


def test_the_snapshot_without_the_switch_shows_the_tags_plate_once_the_camera_missed() -> None:
    c = controller()
    c.machine, _ = tag_only(on=False)
    snap = c.snapshot()

    # a plate in the snapshot: evidence.py photographs the plate camera
    assert (snap.plate, snap.plate_source) == (SKID.plate, "RFID")
    assert snap.flags == [] and not snap.plate_reread

"""Setelan Gate "Plat dari RFID" (plate_from_rfid, migration 0028): a lane IN identified by the
tag alone shows the tag's plate as if read, says nothing about the camera and marks no override,
while ANPR_MISS stays in the flags for the audit (spec 2026-12-22-daftar-tablet-design, goal 7)."""

from dataclasses import replace

from test_lane_in import SKID, at, lane
from test_voice import controller, said

from spbe_edge.orchestrator.checklist import rows
from spbe_edge.orchestrator.lane_in import LaneIn


def tag_only(on: bool) -> tuple[LaneIn, list[str]]:
    g = lane("warn")
    g.rules = replace(g.rules, plate_from_rfid=on)
    g.arrive(at(0))
    g.rfid(at(0.3), "E1", SKID)
    return g, said(g.tick(at(7)))  # identify_s: no plate came


def test_the_switch_off_says_and_shows_the_miss_as_before() -> None:
    g, clips = tag_only(on=False)

    assert clips == ["rfid_valid", "plat_tidak_terbaca"]
    assert g.flags == ["ANPR_MISS"] and not g.plate_from_tag()
    assert rows(g)[0].mark == "override"


def test_the_switch_on_hides_the_miss_but_keeps_the_flag() -> None:
    g, clips = tag_only(on=True)

    assert clips == ["rfid_valid"]  # no plate clip at all
    assert g.flags == ["ANPR_MISS"] and g.plate_from_tag()
    assert rows(g)[0].mark == "ok"


def test_the_snapshot_shows_the_tags_plate_from_rfid() -> None:
    c = controller()
    c.machine, _ = tag_only(on=True)
    snap = c.snapshot()

    assert (snap.plate, snap.plate_source) == (SKID.plate, "RFID")
    assert "ANPR_MISS" not in snap.flags and not snap.plate_reread


def test_the_snapshot_without_the_switch_shows_no_plate() -> None:
    c = controller()
    c.machine, _ = tag_only(on=False)
    snap = c.snapshot()

    assert (snap.plate, snap.plate_source) == (None, None)
    assert snap.flags == ["ANPR_MISS"] and snap.plate_reread

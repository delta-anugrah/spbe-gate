"""Setelan Gate "Plat dari RFID" (plate_from_rfid, migration 0028; Abel 2026-12-22): a lane IN
goes on as soon as the tag names a vehicle, with no wait for the plate camera and its read ignored
(no ANPR_MISS, no PLATE_RFID_MISMATCH); the screen shows the tag's plate as read."""

import asyncio
import uuid
from dataclasses import replace

import pytest
from alembic import command
from conftest import _admin
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from test_gate_portal import OUTSIDE, gate
from test_lane_in import SKID, TRUCK, at, lane
from test_migration_0004 import _sql
from test_migration_0013 import _db
from test_voice import controller, said, spelled

from spbe_edge.db.models import GateEvent
from spbe_edge.orchestrator.checklist import rows
from spbe_edge.orchestrator.lane_in import LaneIn, State
from spbe_edge.topics import AnprRead, AnprTry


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


@pytest.mark.parametrize("on", [True, False])
def test_the_tablet_hears_from_the_first_read_that_the_tag_gives_the_plate(on: bool) -> None:
    c = controller()
    g = c.machine = lane("warn")
    g.rules = replace(g.rules, plate_from_rfid=on, tag_settle_s=2.5)
    g.arrive(at(0))
    untagged = c.snapshot().plate_by_tag
    g.rfid(at(0.3), "E1", SKID)

    assert g.state is State.IDENTIFYING  # the tag still settles
    assert not untagged and c.snapshot().plate_by_tag is on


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


def test_the_cameras_plate_is_not_shown_while_the_tag_settles() -> None:
    g = lane("warn")
    g.rules = replace(g.rules, plate_from_rfid=True, tag_settle_s=2.5)
    g.rfid(at(0), "E1", SKID)
    g.plate(at(1), TRUCK.plate, TRUCK)
    settling = g.shown_plate()
    g.tick(at(3))

    assert settling is None and g.shown_plate() == SKID.plate


@pytest.mark.parametrize(
    ("camera", "same"), [(None, None), ("B 9123 KXA", True), ("B 9128 KXA", False)]
)
async def test_a_pass_keeps_what_the_camera_read_beside_the_tag(
    db: async_sessionmaker[AsyncSession], camera: str | None, same: bool | None
) -> None:
    lane_in, _, clock = gate(db)
    await lane_in.rfid(OUTSIDE)
    if camera:
        read = AnprRead(
            ts=clock.now(), plate=camera, conf=0.9, raw_text=camera, attempt_id=lane_in.attempt_id
        )
        await lane_in._anpr(read)
    await clock.advance(30)
    await lane_in.tick()
    await lane_in.leave()

    async with db() as s:
        [check] = await s.scalars(select(GateEvent).where(GateEvent.type == "ANPR"))
    want: dict[str, object] = {
        "tag": "B 9123 KXA",
        "camera": camera,
        "same": same,
        "claude": False,
        "tries": [],
    }
    assert check.payload == want


def test_a_new_site_has_the_switch_on() -> None:
    server, name, url, cfg = _db()
    try:
        command.upgrade(cfg, "0035")
        off = "INSERT INTO gate_settings (key, enabled) VALUES ('plate_from_rfid', false)"
        asyncio.run(_sql(url, off))  # an installed PC whose Developer page was saved
        command.upgrade(cfg, "0036")
        read = "SELECT enabled FROM gate_settings WHERE key = 'plate_from_rfid'"
        assert [r.enabled for r in asyncio.run(_sql(url, read))] == [True]

        command.downgrade(cfg, "0035")
        assert asyncio.run(_sql(url, read)) == []
    finally:
        asyncio.run(_admin(server, f'DROP DATABASE "{name}" WITH (FORCE)'))


async def test_a_pass_keeps_each_try_judged_by_its_tag(
    db: async_sessionmaker[AsyncSession],
) -> None:
    lane_in, _, clock = gate(db)
    await lane_in.rfid(OUTSIDE)
    assert lane_in.attempt_id is not None
    told = AnprTry(ts=clock.now(), attempt_id=lane_in.attempt_id, n=1, by="local",
                   plate="B 9128 KXA", text="B9128KXA", kept=False)  # fmt: skip
    await lane_in._anpr_try(told)
    await lane_in._anpr_try(told.model_copy(update={"n": 2, "plate": None, "text": "PERTAMINA"}))
    await lane_in._anpr_try(told.model_copy(update={"attempt_id": uuid.uuid4()}))  # another pass
    await clock.advance(30)
    await lane_in.tick()  # the tag decides
    await lane_in.leave()

    async with db() as s:
        [check] = await s.scalars(select(GateEvent).where(GateEvent.type == "ANPR"))
    tries = [(t["n"], t["plate"], t["text"], t["same"]) for t in check.payload["tries"]]
    assert tries == [(1, "B 9128 KXA", "B9128KXA", False), (2, None, "PERTAMINA", None)]

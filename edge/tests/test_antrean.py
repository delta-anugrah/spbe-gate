"""Trucks queueing in view of the gate's antenna (Abel 2026-12-23): only a registered tag starts or
changes a pass, the pass is locked on its truck, several trucks read without a plate are the gate
keeper's pick, a truck that drove off ends its pass, and one that follows through is told."""

import uuid
from dataclasses import replace
from datetime import timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from test_gate_portal import OUTSIDE, UNKNOWN, gate
from test_lane_in import SKID, TRUCK, at, lane, state

from spbe_edge.clock import FakeClock
from spbe_edge.db.models import Attempt, GateEvent, Nonconformity
from spbe_edge.orchestrator.checklist import rows
from spbe_edge.orchestrator.controller import (
    TAG_GONE,
    TAILGATE_AFTER,
    TAILGATE_SHOWN,
    LaneController,
    Refused,
)
from spbe_edge.orchestrator.lane_in import TAG_CHOICE, LaneIn, State
from spbe_edge.orchestrator.lane_out import LaneOut
from spbe_edge.topics import LoopState

STAFF = uuid.uuid4()
BEHIND = "E28011700000020A1B2C3D02"  # seeded, another truck without an open visit


def queue(plate_from_rfid: bool = False) -> LaneIn:
    """Truck SKID in front, TRUCK behind it: both tags read, no plate yet."""
    g = lane("warn")
    g.rules = replace(g.rules, plate_from_rfid=plate_from_rfid, tag_settle_s=2.5)
    g.rfid(at(0), "E1", SKID, 40)
    g.rfid(at(1), "E2", TRUCK, 90)
    return g


# --- foreign tags


def test_an_unregistered_tag_starts_no_pass() -> None:
    g = lane()
    assert g.rfid(at(0), "X", None) == [] and g.state is State.IDLE


def test_an_unregistered_tag_never_replaces_the_trucks_own() -> None:
    g = lane()
    g.rfid(at(0), "E1", SKID)
    g.rfid(at(0.5), "X", None)

    g.plate(at(1), SKID.plate, SKID)

    assert g.rfid_epc == "E1" and g.vehicle == SKID and g.state is State.DOC_CHECK


def test_an_unregistered_tag_shows_on_a_pass_without_a_registered_one() -> None:
    g = lane()
    g.arrive(at(0))
    g.rfid(at(0.5), "X", None)
    alone = g.rfid_epc
    g.rfid(at(1), "E1", SKID)

    assert alone == "X" and g.rfid_epc == "E1"


# --- several trucks


@pytest.mark.parametrize("front", [SKID, TRUCK])
def test_the_plate_says_which_of_the_trucks_read_is_in_front(front: object) -> None:
    g = queue()
    v = SKID if front is SKID else TRUCK
    g.plate(at(2), v.plate, v)

    assert g.vehicle == v and g.state is State.DOC_CHECK and g.flags == []


@pytest.mark.parametrize("plate_from_rfid", [False, True])
def test_without_a_plate_the_gate_keeper_picks(plate_from_rfid: bool) -> None:
    g = queue(plate_from_rfid)
    g.tick(at(3))
    waiting = state(g)
    g.tick(at(7))  # identify_s over: the camera had its chance
    held = (state(g), g.hold, [t.vehicle.plate for t in g.candidates()])
    again = g.rfid(at(8), "E2", TRUCK, 95)

    g.pick(at(9), SKID.id, "GK-001 Nama")

    assert waiting is State.IDENTIFYING
    assert held == (State.HOLD, TAG_CHOICE, [TRUCK.plate, SKID.plate])  # strongest first
    assert again == []  # a repeated read raises the hold only once
    assert g.vehicle == SKID and state(g) is State.DOC_CHECK and g.plate_from_tag()
    assert (rows(g)[0].mark, rows(g)[0].by) == ("manual", "GK-001 Nama")


def test_a_pick_of_a_truck_not_read_changes_nothing() -> None:
    g = queue()
    g.tick(at(7))
    assert g.pick(at(8), uuid.uuid4()) == [] and g.hold == TAG_CHOICE


@pytest.mark.parametrize("tag_check", [True, False])
def test_a_plate_that_fits_none_of_the_tags_is_held_as_strictly_as_with_one_tag(
    tag_check: bool,
) -> None:
    other = replace(SKID, id=uuid.uuid4(), plate="B 1 X")
    g = queue()
    g.rules = replace(g.rules, tag_check=tag_check)
    g.tick(at(7))

    g.plate(at(8), other.plate, other, read=False)  # typed by the gate keeper

    assert g.vehicle == other
    assert (g.hold, g.flags) == (
        ("PLATE_RFID_MISMATCH", []) if tag_check else (None, ["RFID_MISSING"])
    )


@pytest.mark.parametrize("on", [True, False])
def test_the_camera_reading_yet_another_truck_never_decides_among_tags(on: bool) -> None:
    other = replace(SKID, id=uuid.uuid4(), plate="B 1 X")  # registered: maybe a misread
    g = queue(plate_from_rfid=on)
    g.plate(at(2), other.plate, other)
    g.tick(at(7))

    assert (state(g), g.hold, g.vehicle, g.flags) == (State.HOLD, TAG_CHOICE, None, [])
    assert g.shown_plate() is None  # the gate keeper is not told what the camera read


def test_the_cameras_plate_stays_hidden_once_the_choice_is_rejected() -> None:
    g = queue()
    g.plate(at(2), "B 1 X", replace(SKID, id=uuid.uuid4(), plate="B 1 X"))
    g.tick(at(7))
    g.override(at(8), "reject", "bukan truk ini")

    assert state(g) is State.REJECTED and g.shown_plate() is None


def test_a_late_camera_read_never_replaces_a_typed_plate() -> None:
    other = replace(SKID, id=uuid.uuid4(), plate="B 1 X")
    g = queue()
    g.plate(at(2), other.plate, other, read=False)
    g.plate(at(3), TRUCK.plate, TRUCK)
    g.tick(at(7))

    assert g.vehicle == other


def test_the_camera_never_brings_back_a_truck_of_the_other_direction() -> None:
    g = lane("warn")
    g.rules = replace(g.rules, plate_from_rfid=True, tag_settle_s=2.5)
    g.rfid(at(0), "E1", SKID, 80)
    g.rfid(at(1), "E2", TRUCK, 40, here=False)
    g.plate(at(2), TRUCK.plate, TRUCK)
    g.tick(at(3))

    assert g.vehicle == SKID


def test_the_camera_reading_one_of_the_tags_trucks_picks_it() -> None:
    g = queue(plate_from_rfid=True)
    g.plate(at(2), SKID.plate, SKID)

    assert g.vehicle == SKID and g.hold is None


def test_the_pass_is_locked_once_the_tag_decided() -> None:
    g = lane("warn")
    g.rules = replace(g.rules, plate_from_rfid=True, tag_settle_s=2.5)
    g.rfid(at(0), "E1", SKID)
    before = state(g)
    g.tick(at(2.5))

    g.rfid(at(4), "E2", TRUCK, 100)

    assert before is State.IDENTIFYING and g.vehicle == SKID and g.rfid_epc == "E1"


def test_a_truck_of_the_other_direction_is_no_candidate() -> None:
    g = lane("warn")
    g.rfid(at(0), "E1", SKID, 90)
    g.rfid(at(1), "E2", TRUCK, 30, here=False)  # still inside, read by the IN antenna
    g.tick(at(7))

    assert g.vehicle == SKID and g.hold is None


def test_a_stronger_truck_of_the_other_direction_is_asked_about() -> None:
    g = lane("warn")
    g.rfid(at(0), "E1", SKID, 30)
    g.rfid(at(1), "E2", TRUCK, 90, here=False)  # its visit may be stale: it may be in front
    g.tick(at(7))

    assert g.hold == TAG_CHOICE and [t.vehicle for t in g.candidates()] == [TRUCK, SKID]


def test_lane_out_picks_too_before_the_barrier_moves() -> None:
    g = LaneOut(replace(lane("warn").rules, exit_plate_check=False, tag_settle_s=2.5))
    g.rfid(at(0), "E1", SKID)
    first = state(g)
    g.rfid(at(1), "E2", TRUCK)
    g.tick(at(2.5))
    held = g.hold
    g.pick(at(4), TRUCK.id)

    assert first is State.IDENTIFYING and held == TAG_CHOICE
    assert g.vehicle == TRUCK and state(g) is State.VISIT_CHECK


# --- the lane at work


async def test_the_tablet_hears_of_an_unregistered_tag(
    db: async_sessionmaker[AsyncSession],
) -> None:
    lane_in, _, clock = gate(db)
    await lane_in.rfid(UNKNOWN)
    shown = lane_in.snapshot()
    await clock.advance(31)

    assert (shown.state, shown.unknown_tag) == ("IDLE", UNKNOWN)
    assert lane_in.snapshot().unknown_tag is None


async def held_on_two(db: async_sessionmaker[AsyncSession]) -> tuple[LaneController, uuid.UUID]:
    lane_in, _, clock = gate(db)
    await lane_in.rfid(OUTSIDE, 40)
    await lane_in.rfid(BEHIND, 90)
    await clock.advance(2)
    await lane_in.tick()
    choices = lane_in.snapshot().tag_choices
    assert [c.strength for c in choices] == [90, 40]
    return lane_in, choices[1].vehicle_id


async def test_the_gate_keepers_pick_goes_on_and_is_no_nonconformity(
    db: async_sessionmaker[AsyncSession],
) -> None:
    lane_in, front = await held_on_two(db)
    with pytest.raises(Refused, match="NOT_A_CHOICE"):
        await lane_in.pick(uuid.uuid4(), STAFF)
    await lane_in.pick(front, STAFF)
    snap = lane_in.snapshot()
    with pytest.raises(Refused, match="NOT_CHOOSING"):
        await lane_in.pick(front, STAFF)

    assert snap.vehicle is not None and snap.vehicle.id == front and snap.tag_choices == []
    async with db() as s:
        assert (await s.scalars(select(Nonconformity))).all() == []
        steps = (await s.scalars(select(GateEvent).where(GateEvent.type == "OVERRIDE"))).all()
    assert [(p.payload["vehicle"], p.payload["user"]) for p in steps] == [(str(front), str(STAFF))]
    assert [r["strength"] for r in steps[0].payload["read"]] == [90, 40]


async def test_a_truck_that_drove_off_ends_its_pass(db: async_sessionmaker[AsyncSession]) -> None:
    lane_in, clock = await at_documents(db)
    await clock.advance((TAG_GONE - timedelta(seconds=1)).total_seconds())
    await lane_in.rfid(OUTSIDE)  # still there
    await clock.advance((TAG_GONE - timedelta(seconds=1)).total_seconds())
    await lane_in.tick()
    kept = lane_in.machine.state
    await clock.advance(1)
    await lane_in.tick()

    assert kept is State.DOC_CHECK and lane_in.machine.state is State.IDLE
    async with db() as s:
        assert [a.outcome for a in (await s.scalars(select(Attempt))).all()] == ["ABANDONED"]


async def at_documents(
    db: async_sessionmaker[AsyncSession],
) -> tuple[LaneController, FakeClock]:
    lane_in, _, clock = gate(db)
    await lane_in.rfid(OUTSIDE)
    await clock.advance(2)
    await lane_in.tick()
    lane_in.machine.state = State.DOC_CHECK
    return lane_in, clock


@pytest.mark.parametrize("why", ["loop", "passing"])
async def test_a_pass_with_a_truck_under_the_barrier_is_never_ended_by_its_tag(
    db: async_sessionmaker[AsyncSession], why: str
) -> None:
    lane_in, clock = await at_documents(db)
    if why == "loop":
        await lane_in._loop(LoopState(ts=clock.now(), state="occupied"))
    else:
        lane_in.machine.state = State.PASSING
    await clock.advance(2 * TAG_GONE.total_seconds())
    await lane_in.tick()

    assert lane_in.machine.state is not State.IDLE


@pytest.mark.parametrize("state", [s for s in State if s is not State.IDLE])
async def test_update_now_ends_every_pass_but_one_whose_barrier_opens(
    db: async_sessionmaker[AsyncSession], state: State
) -> None:
    lane_in, clock = await at_documents(db)
    await lane_in._loop(LoopState(ts=clock.now(), state="occupied"))
    lane_in.machine.state = state
    await lane_in.clear_for_update()

    kept = state in (State.OPENING, State.PASSING)
    assert lane_in.machine.state is (state if kept else State.IDLE)
    async with db() as s:
        outcomes = [a.outcome for a in (await s.scalars(select(Attempt))).all()]
        steps = (await s.scalars(select(GateEvent))).all()
    assert outcomes == ([None] if kept else ["ABANDONED"])
    assert any("UPDATE" in str(e.payload) for e in steps) is not kept


@pytest.mark.parametrize(("strength", "told"), [(90, True), (50, False)])
async def test_a_truck_close_behind_while_the_loop_stays_occupied_is_told_once(
    db: async_sessionmaker[AsyncSession], strength: int, told: bool
) -> None:
    lane_in, clock = await at_documents(db)
    lane_in.machine.state, lane_in.machine.since = State.PASSING, clock.now()
    await lane_in._loop(LoopState(ts=clock.now(), state="occupied"))
    await lane_in.rfid(BEHIND, strength)
    await lane_in.tick()
    early = lane_in.snapshot().tailgate
    await clock.advance(TAILGATE_AFTER.total_seconds())
    await lane_in.tick()
    await lane_in.tick()
    await lane_in._loop(LoopState(ts=clock.now(), state="clear"))
    after = lane_in.snapshot().tailgate  # both are through: the gate keeper still sees it
    await clock.advance(TAILGATE_SHOWN.total_seconds() + 1)

    assert early is None and (after is not None) == told
    assert lane_in.snapshot().tailgate is None
    async with db() as s:
        alerts = (await s.scalars(select(GateEvent).where(GateEvent.type == "ALERT"))).all()
    assert [a.payload["code"] for a in alerts] == (["TAILGATE"] if told else [])

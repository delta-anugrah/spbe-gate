"""A truck leaving that lane IN took, as no visit says it is inside (it came in unrecorded): lane
OUT's antenna read it first, so the tablet asks, and the gate keeper moves it to lane OUT."""

import uuid

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from test_api_lanes import CFG
from test_gate_portal import OUTSIDE, UNKNOWN, gate

from spbe_edge.clock import FakeClock
from spbe_edge.db.models import Attempt, GateEvent, RfidTag, Visit
from spbe_edge.orchestrator.controller import OUT_FIRST, LaneController, Refused
from spbe_edge.orchestrator.lane_in import State

STAFF = uuid.uuid4()


async def known(lane_in: LaneController, clock: FakeClock) -> None:
    """Lane IN takes the truck by its tag, the plate camera missing it."""
    await lane_in.rfid(OUTSIDE)
    for _ in range(40):
        if lane_in.machine.vehicle is not None:
            return
        await clock.advance(1)
        await lane_in.tick()
    raise AssertionError(lane_in.machine.state)


async def test_the_out_antenna_first_makes_the_tablet_ask(
    db: async_sessionmaker[AsyncSession],
) -> None:
    lane_in, lane_out, clock = gate(db)
    await lane_out.rfid(OUTSIDE)
    await clock.advance(5)
    await known(lane_in, clock)
    await clock.advance(OUT_FIRST.total_seconds())  # still asked later in the pass

    assert lane_in.snapshot().to_exit == "likely" and lane_out.snapshot().to_exit is None


async def test_the_trucks_other_tag_at_the_out_antenna_makes_the_tablet_ask_too(
    db: async_sessionmaker[AsyncSession],
) -> None:
    """A truck has a tag on each side: the two antennas may each read another one of them."""
    other = "E28011606000020412345678"
    async with db.begin() as s:
        first = await s.scalar(select(RfidTag).where(RfidTag.epc == OUTSIDE))
        assert first is not None
        s.add(RfidTag(epc=other, vehicle_id=first.vehicle_id))
    lane_in, lane_out, clock = gate(db)
    await lane_out.rfid(other)
    await clock.advance(5)
    await known(lane_in, clock)

    assert lane_in.snapshot().to_exit == "likely"


@pytest.mark.parametrize("out_read", ["never", "long ago", "another tag", "during the pass"])
async def test_no_question_without_that_read(
    db: async_sessionmaker[AsyncSession], out_read: str
) -> None:
    lane_in, lane_out, clock = gate(db)
    if out_read == "long ago":
        await lane_out.rfid(OUTSIDE)
        await clock.advance(OUT_FIRST.total_seconds() + 1)
    if out_read == "another tag":
        await lane_out.rfid(UNKNOWN)
    await known(lane_in, clock)
    if out_read == "during the pass":
        await lane_out.rfid(OUTSIDE)

    assert lane_in.snapshot().to_exit == "possible"  # the button alone


async def test_a_manual_lane_out_still_tells_the_direction(
    db: async_sessionmaker[AsyncSession],
) -> None:
    lane_in, lane_out, clock = gate(db)
    await lane_out.set_mode("MANUAL")
    await lane_out.rfid(OUTSIDE)
    await known(lane_in, clock)

    assert lane_out.machine.state is State.IDLE and lane_in.snapshot().to_exit == "likely"


async def test_the_truck_moves_to_lane_out_which_holds_it_for_a_reason(
    db: async_sessionmaker[AsyncSession],
) -> None:
    lane_in, lane_out, clock = gate(db)
    await lane_out.set_mode("MANUAL")  # the gate keeper names the truck: no Mulai scan needed
    await lane_out.rfid(OUTSIDE)
    await known(lane_in, clock)
    attempt, plate = lane_in.attempt_id, lane_in.snapshot().vehicle

    assert await lane_in.to_exit(STAFF) is lane_out
    await clock.advance(CFG.timeouts.tag_settle_s)
    await lane_out.tick()

    held = lane_out.snapshot()
    assert lane_in.machine.state is State.IDLE and lane_in.snapshot().to_exit is None
    assert (held.state, held.hold, held.can_allow) == ("HOLD", "NO_OPEN_VISIT", True)
    assert held.barrier == "closed" and held.vehicle == plate
    async with db() as s:
        step = await s.scalar(select(GateEvent).where(GateEvent.type == "OVERRIDE"))
        ended = await s.get(Attempt, attempt)
    assert step is not None and ended is not None and plate is not None
    assert (step.attempt_id, step.payload["action"]) == (attempt, "to_exit")
    assert (step.payload["plate"], step.payload["user"]) == (plate.plate, str(STAFF))
    assert step.payload["out_first"] is True and ended.outcome == "ABANDONED"


async def test_nothing_moves_from_an_idle_lane_or_onto_a_busy_one(
    db: async_sessionmaker[AsyncSession],
) -> None:
    lane_in, lane_out, clock = gate(db)
    with pytest.raises(Refused, match="NOT_LEAVING"):
        await lane_in.to_exit(STAFF)
    await known(lane_in, clock)
    await lane_out.arrive()
    before = lane_in.attempt_id
    with pytest.raises(Refused, match="LANE_BUSY"):
        await lane_in.to_exit(STAFF)

    assert lane_in.attempt_id == before and lane_in.machine.vehicle is not None
    async with db() as s:
        assert await s.scalar(select(GateEvent).where(GateEvent.type == "OVERRIDE")) is None


async def test_never_once_the_barrier_opens_or_without_a_lane_out(
    db: async_sessionmaker[AsyncSession],
) -> None:
    lane_in, _, clock = gate(db)
    await known(lane_in, clock)
    for state in (State.OPENING, State.PASSING):
        lane_in.machine.state = state
        assert lane_in.snapshot().to_exit is None
    lane_in.machine.state, lane_in.portal = State.HOLD, []

    assert lane_in.snapshot().to_exit is None


async def test_lane_out_lets_go_when_lane_in_cannot_be_saved(
    db: async_sessionmaker[AsyncSession], monkeypatch: pytest.MonkeyPatch
) -> None:
    lane_in, lane_out, clock = gate(db)
    await known(lane_in, clock)
    before = lane_in.attempt_id

    async def broken(*_: object) -> None:
        raise ConnectionError("the DB went away")

    monkeypatch.setattr(lane_in, "_apply", broken)
    with pytest.raises(ConnectionError):
        await lane_in.to_exit(STAFF)

    assert lane_out.machine.state is State.IDLE
    assert lane_in.attempt_id == before and lane_in.machine.vehicle is not None


async def test_a_plate_only_truck_is_held_at_lane_out_too_with_who_typed_it(
    db: async_sessionmaker[AsyncSession],
) -> None:
    lane_in, lane_out, clock = gate(db)
    await known(lane_in, clock)
    lane_in.machine.rfid_epc = lane_in.machine.rfid_vehicle = None
    lane_in.machine.plate_typed, lane_in.machine.typed_by = True, "Budi"

    await lane_in.to_exit(STAFF)
    await clock.advance(CFG.timeouts.identify_s)
    await lane_out.tick()

    assert lane_out.machine.typed_by == "Budi" and lane_out.machine.state is State.HOLD
    assert lane_out.snapshot().barrier == "closed"
    async with db() as s:
        assert await s.scalar(select(Visit).where(Visit.state == "COMPLETED")) is None

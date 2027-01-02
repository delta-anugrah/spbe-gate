"""IN and OUT through one portal (pc-spbe-01: one gate, its loop and both readers shared): the
loop starts no pass, one truck at a time, and a tag that just passed rests for TAG_REST so the
OUT antenna does not take the truck that just went in (orchestrator/controller.py)."""

import logging
import uuid
from datetime import datetime, timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from test_api_lanes import CFG, SEED_DAY

from spbe_edge.bus import Bus
from spbe_edge.clock import FakeClock
from spbe_edge.db.models import GateEvent
from spbe_edge.orchestrator.controller import (
    DROP_LOG_EVERY,
    PHOTO_WAIT,
    TAG_REST,
    LaneController,
)
from spbe_edge.orchestrator.lane_in import Effect, LaneIn, State
from spbe_edge.topics import BARRIER_CMD, BarrierState, LoopState

OUTSIDE = "E28011700000020A1B2C3D01"  # seeded, no open visit: its direction is IN
UNKNOWN = "E2801170000000000000FFFF"  # no vehicle: another company's sticker


def gate(db: async_sessionmaker[AsyncSession]) -> tuple[LaneController, LaneController, FakeClock]:
    clock, bus = FakeClock(SEED_DAY), Bus()
    lane_in, lane_out = (LaneController(ln, CFG, db, bus, clock) for ln in CFG.lanes)
    lane_in.portal, lane_out.portal = [lane_out], [lane_in]
    for lane in (lane_in, lane_out):
        lane.loop_sensor = lane.loop_shared = True
    return lane_in, lane_out, clock


async def test_the_shared_loop_neither_starts_nor_drops_a_pass_before_the_raise(
    db: async_sessionmaker[AsyncSession],
) -> None:
    """A5-F7: a person crossing the loop must not throw away the waiting truck's pass."""
    lane_in, lane_out, clock = gate(db)
    occupied = LoopState(ts=clock.now(), state="occupied")

    await lane_in._loop(occupied)
    await lane_out._loop(occupied)
    idle = (lane_in.machine.state, lane_out.machine.state)
    await lane_in.rfid(OUTSIDE)  # the tag names the lane
    await clock.advance(10)
    await lane_in._loop(LoopState(ts=clock.now(), state="clear"))

    assert idle == (State.IDLE, State.IDLE)
    assert lane_in.machine.state is State.IDENTIFYING


async def test_a_rejected_lane_is_free_once_the_shared_loop_clears(
    db: async_sessionmaker[AsyncSession],
) -> None:
    lane_in, _, clock = gate(db)
    await lane_in.rfid(OUTSIDE)
    lane_in.machine.state = State.REJECTED
    await over_the_loop(lane_in, clock, 1)

    assert lane_in.machine.state is State.IDLE


async def raised(lane: LaneController, clock: FakeClock) -> None:
    """The lane's barrier just went up for the truck in hand."""
    lane.machine.state, lane.machine.since = State.PASSING, clock.now()


async def over_the_loop(lane: LaneController, clock: FakeClock, seconds: float) -> None:
    await lane._loop(LoopState(ts=clock.now(), state="occupied"))
    await clock.advance(seconds)
    await lane._loop(LoopState(ts=clock.now(), state="clear"))


MIN_S = CFG.timeouts.passing_min_s


async def test_a_person_on_the_loop_does_not_end_the_pass_but_offers_selesai(
    db: async_sessionmaker[AsyncSession],
) -> None:
    """A5-F1: too short for a truck, so the arms stay up and the gate keeper may say it passed."""
    lane_in, _, clock = gate(db)
    await lane_in.rfid(OUTSIDE)
    await raised(lane_in, clock)
    before = lane_in.snapshot().loop_short
    with lane_in.bus.subscribe(lane_in.lane.id, BARRIER_CMD) as commands:
        await over_the_loop(lane_in, clock, MIN_S - 0.1)
        short = lane_in.snapshot()
        none_sent = commands.empty()
        await over_the_loop(lane_in, clock, MIN_S)  # the truck itself
        sent = commands.get_nowait()

    assert not before and short.loop_short and short.state == "PASSING" and none_sent
    assert (sent.action, sent.reason) == ("close", "LEFT")
    assert lane_in.machine.state is State.IDLE and not lane_in.snapshot().loop_short


async def test_standing_on_the_shared_loop_before_the_raise_does_not_count(
    db: async_sessionmaker[AsyncSession],
) -> None:
    """A5-F1, scenario 2: the gate keeper waves the truck in from under the arms, then steps off."""
    lane_in, _, clock = gate(db)
    await lane_in.rfid(OUTSIDE)
    await lane_in._loop(LoopState(ts=clock.now(), state="occupied"))
    await clock.advance(60)
    await raised(lane_in, clock)
    await clock.advance(1)
    await lane_in._loop(LoopState(ts=clock.now(), state="clear"))

    assert lane_in.machine.state is State.PASSING and lane_in.snapshot().loop_short


async def test_selesai_ends_a_pass_however_short_the_loop_was(
    db: async_sessionmaker[AsyncSession],
) -> None:
    lane_in, _, clock = gate(db)
    await lane_in.rfid(OUTSIDE)
    await raised(lane_in, clock)
    await over_the_loop(lane_in, clock, 0.5)
    await lane_in.leave()

    assert lane_in.machine.state is State.IDLE


async def test_the_tablet_shows_the_arms_and_says_when_they_were_left_up(
    db: async_sessionmaker[AsyncSession],
) -> None:
    """A5-F3: on a gate with lowering relays the badge is what the relays answered."""
    lane_in, lane_out, clock = gate(db)
    where = ["open"]
    for lane in (lane_in, lane_out):
        lane.arms, lane.left_up = (lambda: where[0]), (lambda: where[0] != "closed")
    await lane_in.rfid(OUTSIDE)
    await raised(lane_in, clock)
    passing = [lane.snapshot().barrier_up for lane in (lane_in, lane_out)]
    await lane_in.leave()
    ended = lane_in.snapshot()
    silent = "gerbang_tertutup" not in [clip for _, clip in lane_in._voicing]
    lane_in._voice_on = {}  # every clip on
    where[0] = "closed"
    await lane_in._barrier(BarrierState(ts=clock.now(), state="closed"))
    down = lane_in.snapshot()

    assert passing == [False, False]
    assert (ended.barrier, ended.barrier_up, silent) == ("open", True, True)
    assert (down.barrier, down.barrier_up) == ("closed", False)
    assert [v.clip for v in lane_in._voice][-1] == "gerbang_tertutup"
    assert lane_out._shown is not None  # told at once, not at its next tick
    assert lane_out._shown.barrier == "closed"


async def test_a_lane_of_its_own_still_starts_on_its_loop(
    db: async_sessionmaker[AsyncSession],
) -> None:
    lane_in, _, clock = gate(db)
    lane_in.loop_shared = False

    await lane_in._loop(LoopState(ts=clock.now(), state="occupied"))

    assert lane_in.machine.state is State.IDENTIFYING


async def test_one_truck_at_a_time_through_the_portal(
    db: async_sessionmaker[AsyncSession],
) -> None:
    lane_in, lane_out, _ = gate(db)

    await lane_in.rfid(OUTSIDE)
    await lane_out.rfid(UNKNOWN)  # the OUT reader sees a tag while IN has its truck

    assert (lane_in.machine.state, lane_out.machine.state) == (State.IDENTIFYING, State.IDLE)


async def test_a_tag_that_just_passed_rests_on_every_lane_of_the_portal(
    db: async_sessionmaker[AsyncSession],
) -> None:
    lane_in, lane_out, clock = gate(db)
    await lane_in.rfid(OUTSIDE)
    lane_in.machine.vehicle = lane_in.machine.rfid_vehicle
    lane_in.machine.state = State.PASSING  # the barrier opened for it
    await lane_in.leave()  # through: the loop clear

    await clock.advance((TAG_REST - timedelta(seconds=1)).total_seconds())
    [vehicle] = lane_in._passed
    out_rests = lane_out._resting(OUTSIDE, uuid.UUID(vehicle))  # in view of the OUT antenna
    await lane_in.rfid(OUTSIDE)
    resting = lane_in.machine.state
    await clock.advance(1)
    await lane_in.rfid(OUTSIDE)

    assert out_rests and resting is State.IDLE
    assert lane_in.machine.state is State.IDENTIFYING


async def test_out_says_which_truck_rests_and_counts_down(
    db: async_sessionmaker[AsyncSession],
) -> None:
    lane_in, _, clock = gate(db)
    await lane_in.rfid(OUTSIDE)
    lane_in.machine.vehicle = lane_in.machine.rfid_vehicle
    lane_in.machine.state = State.PASSING
    await lane_in.leave()
    quiet = lane_in.snapshot().tag_rest  # nothing read since

    await clock.advance(10)
    await lane_in.rfid(OUTSIDE)
    told = lane_in.snapshot().tag_rest
    await clock.advance(20)
    later = lane_in.snapshot().tag_rest
    await clock.advance(30)

    assert quiet is None
    assert told is not None and told.plate is not None and told.left_s == 50
    assert later is not None and later.left_s == 30
    assert lane_in.snapshot().tag_rest is None


async def test_the_gate_keeper_skips_the_rest_of_the_truck_shown(
    db: async_sessionmaker[AsyncSession],
) -> None:
    lane_in, lane_out, _ = gate(db)
    await lane_in.rfid(OUTSIDE)
    lane_in.machine.vehicle = lane_in.machine.rfid_vehicle
    lane_in.machine.state = State.PASSING
    await lane_in.leave()
    await lane_in.skip_rest(None)  # no tag shown: nothing to skip
    await lane_in.rfid(OUTSIDE)
    told = lane_in.snapshot().tag_rest
    assert told is not None

    await lane_in.skip_rest("another truck")
    still = lane_in.snapshot().tag_rest
    await lane_in.skip_rest(told.plate)

    assert still is not None
    assert lane_in.machine.state is State.IDENTIFYING and lane_in.machine.tags
    assert lane_in.snapshot().tag_rest is None and lane_out.machine.state is State.IDLE


async def test_a_lost_loop_is_in_the_snapshot(db: async_sessionmaker[AsyncSession]) -> None:
    lane_in, _, _ = gate(db)
    fine = lane_in.snapshot().loop_lost
    lane_in.loop_lost = lambda: True

    assert not fine and lane_in.snapshot().loop_lost


async def test_a_loop_lost_during_the_pass_leaves_selesai_until_it_sees_a_truck(
    db: async_sessionmaker[AsyncSession],
) -> None:
    lane_in, _, clock = gate(db)
    await lane_in.rfid(OUTSIDE)
    lane_in.machine.state = State.PASSING
    lane_in.loop_lost = lambda: True
    lost = lane_in.snapshot().loop_lost
    lane_in.loop_lost = lambda: False  # the ESP32 is back, clear as before: no event
    back = lane_in.snapshot().loop_lost
    await lane_in._loop(LoopState(ts=clock.now(), state="occupied"))
    seen = lane_in.snapshot().loop_lost  # its clear will end the pass
    await clock.advance(MIN_S)
    await lane_in._loop(LoopState(ts=clock.now(), state="clear"))

    assert lost and back and not seen
    assert lane_in.machine.state is State.IDLE and not lane_in.snapshot().loop_lost


@pytest.mark.parametrize("lost", [False, True])
async def test_selesai_says_and_logs_closed_only_when_the_loop_is_read(
    db: async_sessionmaker[AsyncSession], lost: bool
) -> None:
    lane_in, _, _ = gate(db)
    await lane_in.rfid(OUTSIDE)
    lane_in.machine.state = State.PASSING
    attempt = lane_in.attempt_id
    lane_in.loop_lost = lambda: lost

    await lane_in.leave()

    async with db() as s:
        logged = await s.scalars(
            select(GateEvent).where(GateEvent.attempt_id == attempt, GateEvent.type == "BARRIER")
        )
        closes = [e for e in logged if e.payload["action"] == "close"]
    said = [clip for _, clip in lane_in._voicing]  # before the voice switch
    assert lane_in.machine.state is State.IDLE
    assert len(closes) == (0 if lost else 1)
    assert ("gerbang_tertutup" in said) is not lost


async def test_a_truck_that_backs_out_may_come_again_at_once(
    db: async_sessionmaker[AsyncSession],
) -> None:
    lane_in, _, _ = gate(db)
    await lane_in.rfid(OUTSIDE)
    await lane_in.leave()  # never opened: backed out

    await lane_in.rfid(OUTSIDE)

    assert lane_in.machine.state is State.IDENTIFYING


async def test_out_tells_the_tablet_to_wait_while_in_has_the_portal(
    db: async_sessionmaker[AsyncSession],
) -> None:
    lane_in, lane_out, _ = gate(db)
    await lane_in.rfid(OUTSIDE)

    await lane_out.rfid(UNKNOWN)  # a truck at OUT while IN has its truck
    told = lane_out.snapshot().portal_busy
    await lane_in.leave()  # IN done: the notice goes
    gone = lane_out.snapshot().portal_busy

    assert told and not gone and not lane_in.snapshot().portal_busy


async def test_a_tag_not_counted_is_logged_once_per_reason_while_it_stays(
    db: async_sessionmaker[AsyncSession], caplog: pytest.LogCaptureFixture
) -> None:
    lane_in, lane_out, clock = gate(db)
    await lane_in.rfid(OUTSIDE)
    caplog.set_level(logging.INFO, logger="spbe_edge.orchestrator.controller")

    for _ in range(5):  # a truck parked in view of the OUT antenna
        await lane_out.rfid(UNKNOWN)
    once = [r for r in caplog.records if "not counted" in r.getMessage()]
    await clock.advance(DROP_LOG_EVERY.total_seconds())
    await lane_out.rfid(UNKNOWN)
    again = [r for r in caplog.records if "not counted" in r.getMessage()]

    assert len(once) == 1 and once[0].levelno == logging.INFO
    assert "has a truck" in once[0].getMessage() and len(again) == 2


async def test_out_takes_a_truck_never_seen_coming_in_only_once_started_by_hand(
    db: async_sessionmaker[AsyncSession],
) -> None:
    """Developer > Gate Keluar Saja: the tablet's arrive starts lane OUT, and the tag of a truck
    with no open visit (dropped alone) then holds it at NO_OPEN_VISIT, to allow with a reason."""
    _, lane_out, clock = gate(db)
    await lane_out.rfid(OUTSIDE)
    alone = lane_out.machine.state

    await lane_out.arrive()
    await lane_out.rfid(OUTSIDE)
    await clock.advance(CFG.timeouts.tag_settle_s)
    await lane_out.tick()

    assert alone is State.IDLE
    assert (lane_out.machine.state, lane_out.machine.hold) == (State.HOLD, "NO_OPEN_VISIT")


# --- the CCTV photo at gate-out waits for the truck (Abel 2026-12-25: it showed an empty gate)


def leaving(lane_out: LaneController) -> tuple[list[tuple[uuid.UUID, str]], uuid.UUID]:
    """Lane OUT just told its barrier to open: the photo asked for, as `_close` does."""
    taken: list[tuple[uuid.UUID, str]] = []
    lane_out.photo = lambda visit, jenis: taken.append((visit, jenis))
    return taken, uuid.uuid4()


async def open_out(lane_out: LaneController, visit: uuid.UUID) -> None:
    def event(m: LaneIn, now: datetime) -> list[Effect]:
        m.state, m.since = State.PASSING, now
        lane_out._photos.append((visit, "keluar"))
        return []

    await lane_out.act(event)


async def test_the_gate_out_photo_is_taken_once_the_truck_is_on_the_loop(
    db: async_sessionmaker[AsyncSession],
) -> None:
    _, lane_out, clock = gate(db)
    taken, visit = leaving(lane_out)
    await open_out(lane_out, visit)
    at_open = list(taken)
    await clock.advance(2)
    await lane_out._loop(LoopState(ts=clock.now(), state="occupied"))
    await lane_out._loop(LoopState(ts=clock.now(), state="occupied"))

    assert at_open == [] and taken == [(visit, "keluar")]  # one photo, not one per loop read


async def test_the_gate_out_photo_is_at_once_with_the_truck_already_on_the_loop(
    db: async_sessionmaker[AsyncSession],
) -> None:
    _, lane_out, clock = gate(db)
    taken, visit = leaving(lane_out)
    await lane_out._loop(LoopState(ts=clock.now(), state="occupied"))
    await open_out(lane_out, visit)

    assert taken == [(visit, "keluar")]


async def test_a_silent_loop_still_gives_a_gate_out_photo(
    db: async_sessionmaker[AsyncSession],
) -> None:
    _, lane_out, clock = gate(db)
    taken, visit = leaving(lane_out)
    await open_out(lane_out, visit)
    await lane_out.tick()
    early = list(taken)
    await clock.advance(PHOTO_WAIT.total_seconds())
    await lane_out.tick()

    assert early == [] and taken == [(visit, "keluar")]

"""One lane used both ways (SPEC-EDGE §4.7): IN and OUT on one barrier portal and loop take turns,
the first read first; the loop starts no pass on a shared gate and is taken once; a pass ends on
the loop only once its vehicle was on it, and never closes the barrier onto it."""

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from test_api_lanes import CFG, SEED_DAY, SKID_TAG

from spbe_edge.bus import Bus
from spbe_edge.clock import FakeClock
from spbe_edge.config import Settings
from spbe_edge.orchestrator.controller import LaneController, Refused
from spbe_edge.orchestrator.gate import WAIT_FRESH, WAIT_KEPT, link
from spbe_edge.orchestrator.lane_in import State
from spbe_edge.topics import ALERT, BARRIER_CMD, LoopState

Sessions = async_sessionmaker[AsyncSession]
SHARED = CFG.model_copy(
    update={"lanes": [ln.model_copy(update={"io": CFG.lanes[0].io}) for ln in CFG.lanes]}
)


def pair(
    db: Sessions, clock: FakeClock, bus: Bus | None = None, cfg: Settings = SHARED
) -> tuple[LaneController, LaneController]:
    """Lanes IN-1 and OUT-1 as start_lanes links them."""
    bus = bus or Bus()
    inn, out = (LaneController(ln, cfg, db, bus, clock) for ln in cfg.lanes)
    link([inn, out])
    return inn, out


def state(lane: LaneController) -> State:
    return lane.machine.state  # read anew each time (no narrowing across awaits)


async def loop(lanes: list[LaneController], state: str, clock: FakeClock) -> None:
    """Each lane's IO reporting the loop, as two LaneIo on one input do."""
    for lane in lanes:
        await lane._loop(LoopState(ts=clock.now(), state=state))


async def test_a_tag_waits_while_the_other_lane_has_a_vehicle_then_goes(db: Sessions) -> None:
    clock = FakeClock(SEED_DAY)
    inn, out = pair(db, clock)
    await out.arrive()  # a vehicle at the exit
    await inn.rfid(SKID_TAG)  # the skid tank at the entry meanwhile

    shown = inn.snapshot().waiting
    assert state(inn) is State.IDLE
    assert shown is not None and (shown.epc, shown.plate) == (SKID_TAG, "B 9123 KXA")
    with pytest.raises(Refused, match="GATE_BUSY"):
        await inn.arrive()  # nor by the tablet

    await clock.advance(2)
    await out.reset()  # the exit free: the waiting tag, read just now, starts its pass at once

    assert state(inn) is State.IDENTIFYING and inn.machine.rfid_epc == SKID_TAG
    assert inn.snapshot().waiting is None
    assert inn.gate.holder is inn


async def test_a_waiting_tag_not_read_lately_is_dropped(db: Sessions) -> None:
    clock = FakeClock(SEED_DAY)
    inn, out = pair(db, clock)
    await out.arrive()
    await inn.rfid(SKID_TAG)
    await clock.advance(WAIT_FRESH.total_seconds() + 1)
    await out.reset()

    assert state(inn) is State.IDLE and inn.snapshot().waiting is None

    await inn.rfid(SKID_TAG)  # read again: it goes, the gate being free
    assert state(inn) is State.IDENTIFYING


async def test_a_waiting_tag_gone_away_is_forgotten(db: Sessions) -> None:
    clock = FakeClock(SEED_DAY)
    inn, out = pair(db, clock)
    await out.arrive()
    await inn.rfid(SKID_TAG)
    await clock.advance(WAIT_KEPT.total_seconds() + 1)
    await inn.tick()

    assert inn.snapshot().waiting is None


async def test_the_vehicle_just_through_starts_no_pass_on_the_other_lane(db: Sessions) -> None:
    clock = FakeClock(SEED_DAY)
    inn, out = pair(db, clock)
    await inn.rfid(SKID_TAG)
    await out.rfid(SKID_TAG)  # read at the other antenna while it is IN's: not a vehicle for OUT
    assert out.snapshot().waiting is None
    await inn.reset()

    window = SHARED.timeouts.crossread_s
    await clock.advance(window - 1)
    await out.rfid(SKID_TAG)  # still read now and then: still IN's
    await clock.advance(window - 1)
    await out.rfid(SKID_TAG)  # each read keeps it in view
    assert state(out) is State.IDLE

    assert out.gate.through
    await clock.advance(window)  # not read for crossread_s: a vehicle like any other again
    await out.rfid(SKID_TAG)  # (outside, with no visit: lane OUT's own rule leaves it)
    assert out.gate.through == []


async def test_a_shared_loop_starts_no_pass_and_is_taken_once(db: Sessions) -> None:
    clock = FakeClock(SEED_DAY)
    inn, out = pair(db, clock)
    await loop([inn, out], "occupied", clock)  # both lanes' IO report the one loop
    assert (state(inn), state(out)) == (State.IDLE, State.IDLE)

    await inn.rfid(SKID_TAG)  # the vehicle on the loop is read at IN: the loop is IN's
    with pytest.raises(Refused, match="GATE_BUSY"):
        await out.arrive()

    await loop([inn], "clear", clock)  # one IO says clear first: the gate still has the loop
    assert state(inn) is State.IDENTIFYING
    await loop([out], "clear", clock)  # the last: it backed out, as a lane on its own would
    assert state(inn) is State.IDLE and inn.gate.holder is None


async def test_a_lane_on_its_own_starts_a_pass_on_its_loop_as_before(db: Sessions) -> None:
    clock = FakeClock(SEED_DAY)
    inn, out = pair(db, clock, cfg=CFG)  # its own barriers and loop
    await loop([inn], "occupied", clock)

    assert state(inn) is State.IDENTIFYING and state(out) is State.IDLE
    assert not inn.gate.shared


async def test_a_pass_ended_on_the_loop_closes_only_once_the_loop_is_clear(db: Sessions) -> None:
    clock, bus = FakeClock(SEED_DAY), Bus()
    inn, out = pair(db, clock, bus)
    await inn.rfid(SKID_TAG)
    inn.machine.state = State.PASSING  # its barrier open (the full pass: the scenarios)
    await loop([inn, out], "occupied", clock)  # it stopped under the barrier

    with bus.subscribe("IN-1", BARRIER_CMD) as cmds:
        await inn.reset()  # the gate keeper ends it while it is still there
        assert cmds.empty()  # hard rule 3: not onto the vehicle
        assert inn.gate.busy_for(out)  # and the exit waits for the loop too
        await loop([inn, out], "clear", clock)
        assert cmds.get_nowait().action == "close"
    assert not inn.gate.busy_for(out)


async def test_a_truck_that_stops_short_keeps_the_pass_and_tells_the_gate_keeper(
    db: Sessions,
) -> None:
    clock, bus = FakeClock(SEED_DAY), Bus()
    inn, out = pair(db, clock, bus)
    inn.loop_sensor = True
    await inn.rfid(SKID_TAG)
    inn.machine.state, inn.machine.since = State.PASSING, clock.now()

    with bus.subscribe("IN-1", ALERT) as alerts:
        await clock.advance(SHARED.timeouts.passing_s + 1)
        await inn.tick()
        assert alerts.empty()  # not BARRIER_STUCK: nothing is on the loop
        await clock.advance(SHARED.timeouts.pass_wait_s)
        await inn.tick()
        assert alerts.get_nowait().code == "GATE_OPEN_NO_VEHICLE"
    assert state(inn) is State.PASSING and inn.snapshot().loop_missed

    await loop([inn, out], "occupied", clock)  # it moves on after all
    assert not inn.snapshot().loop_missed
    await clock.advance(1)
    await loop([inn, out], "clear", clock)
    assert state(inn) is State.IDLE

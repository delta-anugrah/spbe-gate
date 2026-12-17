"""One lane used both ways (SPEC-EDGE §4.7): IN and OUT on one barrier portal and loop take turns,
the first read first; the loop starts no pass on a shared gate and is taken once; a pass ends on
the loop only once its vehicle was on it, and never closes the barrier onto it."""

import asyncio
import uuid
from datetime import timedelta

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from test_api_lanes import CFG, SEED_DAY, SKID_TAG, TRUCK_TAG

from spbe_edge.bus import Bus
from spbe_edge.clock import FakeClock
from spbe_edge.config import Settings
from spbe_edge.db.models import Attempt
from spbe_edge.orchestrator.controller import LaneController, Refused
from spbe_edge.orchestrator.gate import THROUGH_MAX, WAIT_FRESH, WAIT_KEPT, link
from spbe_edge.orchestrator.lane_in import State
from spbe_edge.topics import ALERT, BARRIER_CMD, LoopState
from spbe_edge.vision.anpr.plate_rules import Plate, normalize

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


def plate(text: str) -> Plate:
    p = normalize(text)
    assert p is not None
    return p


async def queued(lane: LaneController) -> None:
    """Until an event of the lane waits on its lock, behind the act in hand."""
    for _ in range(500):
        if getattr(lane._lock, "_waiters", None):
            return
        await asyncio.sleep(0.01)
    raise AssertionError("no event queued on the lane")


async def test_a_read_queued_behind_an_act_keeps_the_gate(db: Sessions) -> None:
    clock = FakeClock(SEED_DAY)
    inn, out = pair(db, clock)
    go = asyncio.Event()

    async def stall(s: AsyncSession) -> None:
        await go.wait()

    ticking = asyncio.create_task(inn.act(lambda m, now: [], save=stall))  # a tick in hand
    await asyncio.sleep(0)
    read = asyncio.create_task(inn.rfid(SKID_TAG))
    await queued(inn)
    go.set()
    await ticking
    await read

    assert state(inn) is State.IDENTIFYING and inn.gate.holder is inn
    with pytest.raises(Refused, match="GATE_BUSY"):
        await out.arrive()  # never two passes at once


async def test_a_read_queued_behind_the_pass_ending_keeps_the_gate(db: Sessions) -> None:
    clock = FakeClock(SEED_DAY)
    inn, out = pair(db, clock)
    await inn.rfid(SKID_TAG)
    go = asyncio.Event()

    async def stall(s: AsyncSession) -> None:
        await go.wait()

    ending = asyncio.create_task(inn.act(lambda m, now: m.leave(now, "RESET"), save=stall))
    await asyncio.sleep(0)
    read = asyncio.create_task(inn.rfid(TRUCK_TAG))  # the next truck, read meanwhile
    await queued(inn)
    go.set()
    await ending
    await read

    assert state(inn) is State.IDENTIFYING and inn.machine.rfid_epc == TRUCK_TAG
    assert inn.gate.holder is inn
    with pytest.raises(Refused, match="GATE_BUSY"):
        await out.arrive()


async def test_a_pass_that_never_reaches_the_barrier_frees_a_shared_gate(db: Sessions) -> None:
    clock, bus = FakeClock(SEED_DAY), Bus()
    inn, out = pair(db, clock, bus)
    inn.loop_sensor = out.loop_sensor = True
    await inn.rfid(SKID_TAG)
    inn.machine.state, inn.machine.since = State.REJECTED, clock.now()  # the truck turned round
    truck = plate("D 8123 ABC")
    await out.plate(truck, arriving=True)  # a truck at the exit waits
    assert out.snapshot().waiting is not None

    with bus.subscribe("IN-1", ALERT) as alerts:
        await clock.advance(SHARED.timeouts.gate_idle_s - 1)
        await inn.tick()
        assert state(inn) is State.REJECTED and alerts.empty()
        await clock.advance(2)
        await out.plate(truck, arriving=True)  # still read at the exit
        await inn.tick()
        assert alerts.get_nowait().code == "GATE_HELD_TIMEOUT"

    assert state(inn) is State.IDLE
    assert state(out) is State.IDENTIFYING and out.gate.holder is out


async def test_a_hold_on_a_shared_gate_is_told_but_left_to_the_gate_keeper(db: Sessions) -> None:
    clock, bus = FakeClock(SEED_DAY), Bus()
    inn, out = pair(db, clock, bus)
    inn.loop_sensor = out.loop_sensor = True
    await inn.rfid(SKID_TAG)
    m = inn.machine
    m.state, m.hold, m.since = State.HOLD, "VEHICLE_UNKNOWN", clock.now()
    truck = plate("D 8123 ABC")
    await out.plate(truck, arriving=True)

    with bus.subscribe("IN-1", ALERT) as alerts:
        await clock.advance(SHARED.timeouts.gate_idle_s + 1)
        await out.plate(truck, arriving=True)
        await inn.tick()
        assert alerts.get_nowait().code == "GATE_HELD_TIMEOUT"
        await inn.tick()
        assert alerts.empty()  # once

    assert state(inn) is State.HOLD and inn.gate.holder is inn
    assert out.snapshot().waiting is not None


async def test_a_failed_leave_on_the_loop_clear_is_retried_by_the_tick(
    db: Sessions, monkeypatch: pytest.MonkeyPatch
) -> None:
    clock = FakeClock(SEED_DAY)
    inn, out = pair(db, clock)
    await inn.rfid(SKID_TAG)
    inn.machine.state, inn.machine.since = State.PASSING, clock.now()
    await loop([inn, out], "occupied", clock)
    leave, calls = inn.leave, []

    async def flaky(reason: str = "LOOP_CLEAR") -> None:
        calls.append(reason)
        if len(calls) == 1:
            raise RuntimeError("DB away")
        await leave(reason)

    monkeypatch.setattr(inn, "leave", flaky)
    await inn._loop(LoopState(ts=clock.now(), state="clear"))
    with pytest.raises(RuntimeError):
        await out._loop(LoopState(ts=clock.now(), state="clear"))  # the last clear: leave fails
    assert state(inn) is State.PASSING

    await inn.tick()
    assert state(inn) is State.IDLE and inn.gate.holder is None


async def test_a_plate_only_pass_keeps_its_vehicle_off_the_other_lane(db: Sessions) -> None:
    clock = FakeClock(SEED_DAY)
    inn, out = pair(db, clock)
    await inn.plate(plate("B 9123 KXA"), arriving=True)  # the truck photo, no tag read
    vehicle = inn.machine.plate_vehicle
    assert vehicle is not None and inn.machine.rfid_epc is None
    await inn.reset()

    window = timedelta(seconds=SHARED.timeouts.crossread_s)
    assert inn.gate.cross_read(out, SKID_TAG, vehicle.id, window)


async def test_a_vehicle_parked_by_the_antennas_counts_again_in_the_end(db: Sessions) -> None:
    clock = FakeClock(SEED_DAY)
    inn, out = pair(db, clock)
    await inn.rfid(SKID_TAG)
    await inn.reset()
    window = SHARED.timeouts.crossread_s
    w = timedelta(seconds=window)

    for _ in range(2 * THROUGH_MAX - 1):  # read every half window: kept in view
        await clock.advance(window / 2)
        assert out.gate.cross_read(out, SKID_TAG, None, w)
    await clock.advance(window / 2)  # but not past THROUGH_MAX windows since it went through
    assert not out.gate.cross_read(out, SKID_TAG, None, w)


@pytest.mark.parametrize("opened", [False, True])
async def test_a_new_pass_behind_a_vehicle_still_on_the_loop(db: Sessions, opened: bool) -> None:
    clock, bus = FakeClock(SEED_DAY), Bus()
    inn, out = pair(db, clock, bus)
    await inn.rfid(SKID_TAG)
    inn.machine.state = State.PASSING
    await loop([inn, out], "occupied", clock)
    await inn.reset()  # ended on the loop: its close waits for the clear
    await inn.rfid(TRUCK_TAG)  # the next truck, read behind it
    assert state(inn) is State.IDENTIFYING and not inn._on_loop  # not the first truck's loop
    if opened:
        inn.machine.state = State.PASSING  # its barrier opened before the first truck moved on

    with bus.subscribe("IN-1", BARRIER_CMD) as cmds:
        await loop([inn, out], "clear", clock)  # the first truck drives on
        if opened:
            assert state(inn) is State.PASSING and cmds.empty()  # not onto the next truck
        else:
            assert state(inn) is State.IDENTIFYING
            assert cmds.get_nowait().action == "close"  # the first truck's barrier


async def test_a_refused_act_that_frees_the_gate_wakes_the_other_lane(db: Sessions) -> None:
    clock = FakeClock(SEED_DAY)
    inn, out = pair(db, clock)
    inn.gate.holder = inn  # claimed by an event about to be refused
    await out.plate(plate("D 8123 ABC"), arriving=True)
    assert out.snapshot().waiting is not None

    with pytest.raises(Refused, match="NO_VEHICLE_INSIDE"):
        await inn.cancel_visit(uuid.uuid4(), "uji")
    assert inn.gate.holder is out and state(out) is State.IDENTIFYING


async def test_barrier_stuck_counts_from_the_vehicle_on_the_loop(db: Sessions) -> None:
    clock, bus = FakeClock(SEED_DAY), Bus()
    inn, out = pair(db, clock, bus)
    inn.loop_sensor = True
    await inn.rfid(SKID_TAG)
    inn.machine.state, inn.machine.since = State.PASSING, clock.now()
    t = SHARED.timeouts
    await clock.advance(t.pass_wait_s - 1)  # a slow truck, still in time

    with bus.subscribe("IN-1", ALERT) as alerts:
        await loop([inn, out], "occupied", clock)
        await inn.tick()
        assert alerts.empty()
        await clock.advance(t.passing_s + 1)
        await inn.tick()
        assert alerts.get_nowait().code == "BARRIER_STUCK"


async def attempts(db: Sessions) -> int:
    async with db() as s:
        return await s.scalar(select(func.count()).select_from(Attempt)) or 0


async def test_an_unreadable_board_starts_and_ends_no_pass(db: Sessions) -> None:
    clock, bus = FakeClock(SEED_DAY), Bus()
    inn, out = pair(db, clock, bus, cfg=CFG)  # a lane with its own loop
    before = await attempts(db)
    lost = LoopState(ts=clock.now(), state="occupied", unknown=True)  # the ESP32 off WiFi

    await inn._loop(lost)
    assert state(inn) is State.IDLE and inn.gate.occupied  # busy: no close onto it
    with bus.subscribe("IN-1", BARRIER_CMD) as cmds:
        await clock.advance(5)
        await inn._loop(LoopState(ts=clock.now(), state="clear"))  # it answers again: clear
        assert cmds.empty()
    assert state(inn) is State.IDLE and not inn.gate.occupied
    assert await attempts(db) == before  # no attempt, so no visit either


async def test_a_board_back_with_a_vehicle_on_the_loop_frees_the_shared_gate(db: Sessions) -> None:
    clock = FakeClock(SEED_DAY)
    inn, out = pair(db, clock)
    for lane in (inn, out):
        await lane._loop(LoopState(ts=clock.now(), state="occupied", unknown=True))

    await loop([inn, out], "occupied", clock)  # the board back: a truck really stands there
    assert not inn.gate.unknown and inn.gate.occupied  # a real vehicle now, its clear ends it
    await loop([inn, out], "clear", clock)
    assert not inn.gate.occupied


async def test_an_unreadable_board_lets_neither_lane_of_a_shared_gate_claim(db: Sessions) -> None:
    clock = FakeClock(SEED_DAY)
    inn, out = pair(db, clock)
    for lane in (inn, out):  # both lanes' IO: the one board unreadable
        await lane._loop(LoopState(ts=clock.now(), state="occupied", unknown=True))

    with pytest.raises(Refused, match="GATE_BUSY"):
        await out.arrive()
    await inn.rfid(SKID_TAG)  # read at IN: waits too
    assert state(inn) is State.IDLE and inn.snapshot().waiting is not None

    await loop([inn, out], "clear", clock)  # the board back, nothing there
    assert not inn.gate.unknown
    assert state(inn) is State.IDENTIFYING  # the waiting tag goes

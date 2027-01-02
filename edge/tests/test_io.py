"""A lane's loop and barrier (SPEC-EDGE §3.2, §3.4) on the sim IO module and a fake clock: the
loop debounce, the open pulse, and the safety rule (hard rule 3): never close onto a vehicle."""

import asyncio
import logging
from collections.abc import AsyncIterator, Coroutine
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Literal

import pytest

from spbe_edge.api.barrier import _move
from spbe_edge.bus import Bus
from spbe_edge.clock import FakeClock
from spbe_edge.config import LaneConfig, load_config
from spbe_edge.devices.io import RAISE_GAP_S, RAISE_RETRY_S, LaneIo, link_portals
from spbe_edge.devices.io_sim import SimIoModule
from spbe_edge.topics import ALERT, BARRIER_CMD, BARRIER_STATE, LOOP, BarrierCmd, Barriers

CFG = load_config(Path(__file__).parents[1] / "config.example.yaml")
LANE = CFG.lanes[0]  # IN-1
(COIL,), LOOP_INPUT = LANE.io.barrier_coils, LANE.io.loop_input
PULSE_MS = CFG.timeouts.barrier_pulse_ms  # 500
T0 = datetime(2026, 11, 4, 3, 0, tzinfo=UTC)


def at(s: float) -> datetime:
    return T0 + timedelta(seconds=s)


class DeadModule(SimIoModule):
    """A module that cannot be reached."""

    async def read_input(self, idx: int) -> bool:
        raise OSError("io module unreachable")

    async def pulse(self, coil: int, ms: int) -> None:
        raise OSError("io module unreachable")


@dataclass
class Gate:
    io: LaneIo
    module: SimIoModule
    clock: FakeClock
    bus: Bus

    def vehicle(self, on_loop: bool) -> None:
        self.module.inputs[LOOP_INPUT] = on_loop

    def command(self, action: Literal["open", "close"]) -> None:
        self.bus.publish(LANE.id, BARRIER_CMD, BarrierCmd(action=action, reason="test"))


def gate_with(module_type: type[SimIoModule] = SimIoModule) -> Gate:
    clock, bus = FakeClock(T0), Bus()
    module = module_type(clock)
    return Gate(LaneIo(LANE, module, PULSE_MS, bus, clock), module, clock, bus)


@pytest.fixture
def gate() -> Gate:
    return gate_with()


async def test_open_pulses_the_barrier_relay(gate: Gate) -> None:
    with gate.bus.subscribe(LANE.id, BARRIER_STATE) as barrier:
        opening = asyncio.create_task(gate.io.open())
        await gate.clock.advance(0.25)
        during = gate.module.coils.get(COIL)
        await gate.clock.advance(0.25)
        await opening

        assert during is True
        assert gate.module.coils[COIL] is False
        assert barrier.get_nowait().state == "open"


async def test_close_is_refused_while_the_loop_is_occupied(
    gate: Gate, caplog: pytest.LogCaptureFixture
) -> None:
    gate.module.coils[COIL] = True  # a barrier held open
    gate.vehicle(on_loop=True)
    with (
        gate.bus.subscribe(LANE.id, ALERT) as alerts,
        gate.bus.subscribe(LANE.id, BARRIER_STATE) as barrier,
        caplog.at_level(logging.WARNING),
    ):
        closed = await gate.io.close()

        assert closed == "LOOP_OCCUPIED"
        assert gate.module.coils[COIL] is True
        assert alerts.get_nowait().code == "BARRIER_CLOSE_BLOCKED"
        assert barrier.empty()
        assert "close refused" in caplog.text


async def test_close_goes_ahead_on_a_clear_loop(gate: Gate) -> None:
    gate.module.coils[COIL] = True
    with gate.bus.subscribe(LANE.id, BARRIER_STATE) as barrier:
        closed = await gate.io.close()

        assert closed is None
        assert gate.module.coils[COIL] is False
        assert barrier.get_nowait().state == "closed"


async def test_close_is_refused_when_the_loop_cannot_be_read() -> None:
    gate = gate_with(DeadModule)
    gate.module.coils[COIL] = True
    with gate.bus.subscribe(LANE.id, ALERT) as alerts:
        closed = await gate.io.close()
        again = await gate.io.close()

        assert closed == again == "LOOP_UNREADABLE"
        assert gate.module.coils[COIL] is True
        codes = [alerts.get_nowait().code for _ in range(3)]
        assert codes == ["IO_UNREACHABLE", "BARRIER_CLOSE_BLOCKED", "BARRIER_CLOSE_BLOCKED"]
        assert alerts.empty()  # one IO_UNREACHABLE per outage


async def test_selesai_with_a_lost_loop_never_lowers_the_barrier() -> None:
    gate = gate_with(DeadModule)
    before = gate.io.loop_lost()

    refused = await gate.io.close(auto=True)  # what the controller's leave asks for

    assert refused == "LOOP_UNREADABLE" and not before and gate.io.loop_lost()
    assert COIL not in gate.module.coils


async def test_the_loop_counts_once_it_held_for_200_ms(gate: Gate) -> None:
    with gate.bus.subscribe(LANE.id, LOOP) as loop:
        running = asyncio.create_task(gate.io.run())
        await gate.clock.advance(0.05)  # first poll, at 0: the loop as it is
        start = loop.get_nowait()
        gate.vehicle(on_loop=True)
        await gate.clock.advance(0.2)  # polls at 0.1 and 0.2: held 0.1 s
        early = loop.empty()
        await gate.clock.advance(0.1)  # poll at 0.3: held 0.2 s
        running.cancel()
        occupied = loop.get_nowait()

        assert (start.state, start.ts) == ("clear", T0)
        assert early
        assert (occupied.state, occupied.ts) == ("occupied", at(0.3))


async def test_a_blip_on_the_loop_under_200_ms_does_not_count(gate: Gate) -> None:
    with gate.bus.subscribe(LANE.id, LOOP) as loop:
        running = asyncio.create_task(gate.io.run())
        await gate.clock.advance(0.05)
        gate.vehicle(on_loop=True)
        await gate.clock.advance(0.1)  # read once, at 0.1
        gate.vehicle(on_loop=False)
        await gate.clock.advance(1)
        running.cancel()

        assert loop.get_nowait().state == "clear"
        assert loop.empty()


async def test_close_waits_until_the_loop_settled_clear(gate: Gate) -> None:
    running = asyncio.create_task(gate.io.run())
    gate.vehicle(on_loop=True)
    await gate.clock.advance(0.05)  # occupied from the first poll
    gate.vehicle(on_loop=False)
    await gate.clock.advance(0.1)  # clear for one read only
    settling = await gate.io.close()
    await gate.clock.advance(0.2)
    settled = await gate.io.close()
    running.cancel()

    assert settling == "LOOP_OCCUPIED"
    assert settled is None


async def test_the_barrier_follows_the_commands_on_the_bus(gate: Gate) -> None:
    with gate.bus.subscribe(LANE.id, ALERT) as alerts:
        running = asyncio.create_task(gate.io.run())
        await gate.clock.advance(0.05)
        gate.command("open")
        await gate.clock.advance(0.25)
        opened = gate.module.coils.get(COIL)
        gate.vehicle(on_loop=True)
        await gate.clock.advance(0.5)
        gate.command("close")
        await gate.clock.advance(0.05)
        running.cancel()

        assert opened is True
        assert alerts.get_nowait().code == "BARRIER_CLOSE_BLOCKED"


async def test_the_barrier_counts_as_closed_once_the_vehicle_left_the_loop(gate: Gate) -> None:
    with gate.bus.subscribe(LANE.id, BARRIER_STATE) as barrier:
        running = asyncio.create_task(gate.io.run())
        await gate.clock.advance(0.05)
        gate.command("open")
        await gate.clock.advance(0.5)
        gate.vehicle(on_loop=True)
        await gate.clock.advance(0.5)
        opened, still = barrier.get_nowait().state, barrier.empty()
        gate.vehicle(on_loop=False)
        await gate.clock.advance(0.5)
        running.cancel()

        assert (opened, still) == ("open", True)
        assert barrier.get_nowait().state == "closed"  # auto-close (§3.4, OQ #4)


async def test_an_unreachable_module_is_a_barrier_fault_and_one_warning(
    caplog: pytest.LogCaptureFixture,
) -> None:
    gate = gate_with(DeadModule)
    with (
        gate.bus.subscribe(LANE.id, BARRIER_STATE) as barrier,
        gate.bus.subscribe(LANE.id, LOOP) as loop,
        caplog.at_level(logging.WARNING),
    ):
        running = asyncio.create_task(gate.io.run())
        await gate.clock.advance(1)
        opening = asyncio.create_task(gate.io.open())
        await gate.clock.advance(RAISE_RETRY_S + RAISE_GAP_S)
        assert await opening is False
        alive = not running.done()
        running.cancel()

        assert alive
        assert barrier.get_nowait().state == "fault"
        assert loop.empty()
        assert caplog.text.count("loop input unreadable") == 1


TWO = LANE.model_copy(update={"io": LANE.io.model_copy(update={"barrier_coils": [0, 2]})})


@pytest.mark.parametrize(
    ("lane", "which", "coils"),
    [
        (TWO, "both", {0, 2}),
        (TWO, "left", {0}),
        (TWO, "right", {2}),
        (LANE, "right", {COIL}),  # one barrier: its only coil, whatever was asked
    ],
)
async def test_open_pulses_the_chosen_barriers(
    lane: LaneConfig, which: Barriers, coils: set[int]
) -> None:
    clock, bus = FakeClock(T0), Bus()
    module = SimIoModule(clock)
    lane_io = LaneIo(lane, module, PULSE_MS, bus, clock)
    opening = asyncio.create_task(lane_io.open(which))
    await clock.advance(0.25)
    during = {c for c, on in module.coils.items() if on}
    await clock.advance(0.25)
    await opening
    assert during == coils  # pulsed together
    module.coils.update(dict.fromkeys(lane.io.barrier_coils, True))
    assert await lane_io.close() is None
    assert not any(module.coils.values())  # close sets every coil off


PORTAL = LANE.model_copy(
    update={"io": LANE.io.model_copy(update={"barrier_coils": [1, 3], "close_coils": [2, 4]})}
)


class NoInputs(SimIoModule):
    """A relay board: no loop input to read."""

    async def read_input(self, idx: int) -> bool:
        raise NotImplementedError


@pytest.mark.parametrize(("which", "coils"), [("both", {2, 4}), ("left", {2}), ("right", {4})])
async def test_close_pulses_the_chosen_lowering_relays(which: Barriers, coils: set[int]) -> None:
    clock, bus = FakeClock(T0), Bus()
    module = SimIoModule(clock)
    lane_io = LaneIo(PORTAL, module, PULSE_MS, bus, clock)
    closing = asyncio.create_task(lane_io.close(which))
    await clock.advance(1)
    assert await closing is None
    assert set(module.coils) == coils
    assert not any(module.coils.values())


SHARED = LANE.model_copy(
    update={"io": LANE.io.model_copy(update={"barrier_coils": [2, 4], "close_coils": [3, 3]})}
)


class Counting(SimIoModule):
    def __init__(self, clock: FakeClock) -> None:
        super().__init__(clock)
        self.pulsed: list[int] = []

    async def pulse(self, coil: int, ms: int) -> None:
        self.pulsed.append(coil)
        await super().pulse(coil, ms)


@pytest.mark.parametrize("which", ["both", "left", "right"])
async def test_one_shared_lowering_relay_pulses_once(which: Barriers) -> None:
    clock, bus = FakeClock(T0), Bus()
    module = Counting(clock)
    lane_io = LaneIo(SHARED, module, PULSE_MS, bus, clock)
    closing = asyncio.create_task(lane_io.close(which))
    await clock.advance(0.5)
    assert await closing is None
    assert module.pulsed == [3]  # either side lowers both: relay 3, one pulse


async def test_a_lane_with_no_loop_closes_without_reading_it() -> None:
    clock, bus = FakeClock(T0), Bus()
    module = NoInputs(clock)
    lane_io = LaneIo(PORTAL, module, PULSE_MS, bus, clock, watch_loop=False)
    with (
        bus.subscribe(LANE.id, ALERT) as alerts,
        bus.subscribe(LANE.id, BARRIER_STATE) as barrier,
    ):
        running = asyncio.create_task(lane_io.run())
        await clock.advance(0.05)
        bus.publish(LANE.id, BARRIER_CMD, BarrierCmd(action="close", reason="LEFT", which="right"))
        await clock.advance(0.25)
        during = {c for c, on in module.coils.items() if on}
        await clock.advance(0.5)
        running.cancel()

        assert during == {4}
        assert barrier.get_nowait().state == "closed"
        assert alerts.empty()  # no IO_UNREACHABLE, no BARRIER_CLOSE_BLOCKED


async def test_a_shared_portal_stays_up_while_the_other_lane_still_uses_it() -> None:
    """IN and OUT share the barriers: a pass ending on one lane must not lower them onto the
    other lane's truck; the last lane to let go lowers them."""
    clock, bus = FakeClock(T0), Bus()
    module = NoInputs(clock)
    out = PORTAL.model_copy(update={"id": "OUT-1"})
    a = LaneIo(PORTAL, module, PULSE_MS, bus, clock, watch_loop=False)
    b = LaneIo(out, module, PULSE_MS, bus, clock, watch_loop=False)
    a.sharing, b.sharing = [b], [a]

    async def done(step: Coroutine[Any, Any, Any]) -> Any:
        task = asyncio.create_task(step)
        await clock.advance(1.1)
        return await task

    with bus.subscribe(LANE.id, ALERT) as alerts:
        await done(a.open())
        await done(b.open())
        assert await done(a.close(auto=True)) == "PORTAL_BUSY"
        assert "OUT-1" in alerts.get_nowait().message
        assert await done(b.close(auto=True)) is None


async def test_a_refused_hand_close_keeps_the_lanes_claim() -> None:
    """A Perangkat or Palang Darurat close refused (the other lane uses the portal) must not
    drop this lane's own claim: the other lane's close stays refused too."""
    clock, bus = FakeClock(T0), Bus()
    module = NoInputs(clock)
    out = PORTAL.model_copy(update={"id": "OUT-1"})
    a = LaneIo(PORTAL, module, PULSE_MS, bus, clock, watch_loop=False)
    b = LaneIo(out, module, PULSE_MS, bus, clock, watch_loop=False)
    a.sharing, b.sharing = [b], [a]

    async def done(step: Coroutine[Any, Any, Any]) -> Any:
        task = asyncio.create_task(step)
        await clock.advance(1.1)
        return await task

    await done(a.open())
    await done(b.open())
    assert await done(a.close()) == "PORTAL_BUSY"
    assert await done(b.close()) == "PORTAL_BUSY"  # a still holds it
    assert module.coils == {1: False, 3: False}  # raised, never lowered


class TwoLoops(SimIoModule):
    """IN-1's and OUT-1's loops on one module; a loop in `dead` cannot be read."""

    def __init__(self, clock: FakeClock) -> None:
        super().__init__(clock)
        self.dead: set[int] = set()

    async def read_input(self, idx: int) -> bool:
        if idx in self.dead:
            raise OSError("io module unreachable")
        return await super().read_input(idx)


@pytest.mark.parametrize(("other", "refused"), [("occupied", "PORTAL_BUSY"), ("dead", None)])
async def test_the_other_lanes_loop_is_read_afresh_before_a_shared_close(
    other: str, refused: str | None
) -> None:
    """OUT-1's truck under the shared barriers, its loop never published (its watch is down, or
    its module just dropped out): IN-1 must not lower onto it."""
    clock, bus = FakeClock(T0), Bus()
    module = TwoLoops(clock)
    out_loop = LOOP_INPUT + 1
    out = PORTAL.model_copy(
        update={"id": "OUT-1", "io": PORTAL.io.model_copy(update={"loop_input": out_loop})}
    )
    a = LaneIo(PORTAL, module, PULSE_MS, bus, clock)
    b = LaneIo(out, module, PULSE_MS, bus, clock)
    a.sharing, b.sharing = [b], [a]
    if other == "occupied":
        module.inputs[out_loop] = True
    else:
        module.dead.add(out_loop)
    with bus.subscribe(LANE.id, ALERT) as alerts:
        assert await a.close() == (refused or "LOOP_UNREADABLE")
        assert "OUT-1" in alerts.get_nowait().message
    assert module.coils == {}  # nothing pulsed
    module.inputs[out_loop] = False
    module.dead.clear()
    closing = asyncio.create_task(a.close())
    await clock.advance(1.1)
    assert await closing is None


async def test_an_emergency_raise_and_an_automatic_close_never_interleave() -> None:
    """The hold is judged under the portal's lock: a LEFT close arriving while Palang Darurat
    raises waits for the raise, then is skipped; one already lowering finishes before the
    raise, which then leaves the barriers up."""
    clock, bus = FakeClock(T0), Bus()
    module = Counting(clock)
    a = LaneIo(PORTAL, module, PULSE_MS, bus, clock, watch_loop=False)

    a.hold()
    raising = asyncio.create_task(a.open())
    await clock.advance(0.1)  # mid-pulse
    closing = asyncio.create_task(a.close(auto=True))
    await clock.advance(2)
    assert await raising and await closing is None
    assert sorted(module.pulsed) == [1, 3]  # the close was skipped

    a.end_hold()
    module.pulsed.clear()
    closing = asyncio.create_task(a.close(auto=True))
    await clock.advance(0.1)  # lowering, no hold yet
    a.hold()
    raising = asyncio.create_task(a.open())
    await clock.advance(2)
    assert await closing is None and await raising
    assert module.pulsed == [2, 4, 1, 3]  # down first, then up: never up then down


async def test_the_loop_view_shows_the_published_loop_and_when(gate: Gate) -> None:
    assert gate.io.loop_view() == (True, None, False, None)  # nothing read yet
    running = asyncio.create_task(gate.io.run())
    gate.vehicle(on_loop=True)
    await gate.clock.advance(0.05)
    running.cancel()
    assert gate.io.loop_view() == (True, True, False, T0)


async def test_a_failed_close_says_fault_and_keeps_the_error() -> None:
    clock, bus = FakeClock(T0), Bus()
    lane_io = LaneIo(PORTAL, DeadModule(clock), PULSE_MS, bus, clock, watch_loop=False)
    assert await lane_io.close() == "FAULT"
    assert isinstance(lane_io.fault, OSError)


async def test_an_emergency_hold_skips_the_automatic_close_until_it_ends(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Palang Darurat: the portal's hold (either lane) keeps the LEFT close from lowering."""
    clock, bus = FakeClock(T0), Bus()
    module = Counting(clock)
    out = PORTAL.model_copy(update={"id": "OUT-1"})
    a = LaneIo(PORTAL, module, PULSE_MS, bus, clock, watch_loop=False)
    b = LaneIo(out, module, PULSE_MS, bus, clock, watch_loop=False)
    a.sharing, b.sharing = [b], [a]
    left = BarrierCmd(action="close", reason="LEFT")
    with caplog.at_level(logging.WARNING):
        running = asyncio.create_task(b.run())
        await clock.advance(0.05)
        a.hold()
        assert b.emergency() == a.emergency() == T0 + timedelta(seconds=0.05)
        bus.publish(out.id, BARRIER_CMD, left)
        await clock.advance(0.6)
        skipped = list(module.pulsed)
        b.end_hold()  # from the other lane: the portal's hold
        assert a.emergency() is None
        bus.publish(out.id, BARRIER_CMD, left)
        await clock.advance(1.1)
        running.cancel()
    assert skipped == []
    assert "automatic close skipped" in caplog.text
    assert sorted(module.pulsed) == [2, 4]  # lowered once the hold ended


class Recorded(TwoLoops):
    """Two loops, every pulse counted."""

    def __init__(self, clock: FakeClock) -> None:
        super().__init__(clock)
        self.pulsed: list[int] = []
        self.lost: tuple[int, ...] = ()  # relays that move, but whose answer never arrives

    async def pulse(self, coil: int, ms: int) -> None:
        self.pulsed.append(coil)
        await super().pulse(coil, ms)
        if coil in self.lost:
            raise OSError("no answer")


OUT_LOOP = LOOP_INPUT + 1


@dataclass
class Lowered:
    """IN-1 and OUT-1 sharing PORTAL, IN-1 just lowered it at T0 + 1 s."""

    a: LaneIo
    module: Recorded
    clock: FakeClock
    bus: Bus
    rows: list[tuple[str, dict[str, str | None]]]


async def lowered(
    watch: bool = True, fail_record: bool = False, lost: tuple[int, ...] = ()
) -> Lowered:
    clock, bus = FakeClock(T0), Bus()
    module = Recorded(clock)
    module.lost = lost
    rows: list[tuple[str, dict[str, str | None]]] = []

    async def record(lane_id: str, payload: dict[str, str | None]) -> None:
        if fail_record:
            raise OSError("db down")
        rows.append((lane_id, payload))

    out = PORTAL.model_copy(
        update={"id": "OUT-1", "io": PORTAL.io.model_copy(update={"loop_input": OUT_LOOP})}
    )
    a = LaneIo(PORTAL, module, PULSE_MS, bus, clock, watch, reverse_s=6, record=record)
    b = LaneIo(out, module, PULSE_MS, bus, clock, watch)
    a.sharing, b.sharing = [b], [a]
    closing = asyncio.create_task(a.close())
    await clock.advance(1)
    assert await closing == ("FAULT" if lost else None)
    module.pulsed.clear()
    return Lowered(a, module, clock, bus, rows)


@pytest.mark.parametrize("loop", [LOOP_INPUT, OUT_LOOP])
async def test_a_loop_occupied_while_lowering_raises_the_barriers_at_once(loop: int) -> None:
    """Either lane's loop of the portal: the first raw read, no 200 ms debounce."""
    g = await lowered()
    with g.bus.subscribe(LANE.id, ALERT) as alerts:
        await g.clock.advance(2)
        g.module.inputs[loop] = True
        await g.clock.advance(0.03)  # one REVERSE_POLL_S
        raised = list(g.module.pulsed)
        await g.clock.advance(1)
        alert = alerts.get_nowait()
    assert raised == [1, 3]  # the raise relays, mid-pulse already
    assert (alert.code, alert.severity) == ("BARRIER_REVERSED", "critical")
    expected = "IN-1" if loop == LOOP_INPUT else "OUT-1"
    assert g.rows == [
        (
            LANE.id,
            {
                "action": "open",
                "basis": "REVERSE",
                "which": "both",
                "loop_lane": expected,
                "result": "done",
            },
        )
    ]


@pytest.mark.parametrize("lost", [(2, 4), (2,)])
async def test_a_lowering_whose_answer_was_lost_still_raises_for_a_truck(
    lost: tuple[int, ...],
) -> None:
    """The pulse may have landed: the barriers can be coming down although close() says FAULT."""
    g = await lowered(lost=lost)
    await g.clock.advance(2)
    assert g.module.pulsed == []  # a clear loop raises nothing
    g.module.inputs[LOOP_INPUT] = True
    await g.clock.advance(1)
    assert g.module.pulsed == [1, 3]
    assert [row[1]["basis"] for row in g.rows] == ["REVERSE"]


async def test_a_reversal_happens_once_per_lowering() -> None:
    g = await lowered()
    for _ in range(3):
        g.module.inputs[LOOP_INPUT] = True
        await g.clock.advance(0.6)
        g.module.inputs[LOOP_INPUT] = False
        await g.clock.advance(0.6)
    assert g.module.pulsed == [1, 3]
    assert len(g.rows) == 1


async def test_no_reversal_after_the_window_or_on_a_clear_loop() -> None:
    g = await lowered()
    await g.clock.advance(6.1)  # the loop stayed clear the whole window
    g.module.inputs[LOOP_INPUT] = True
    await g.clock.advance(1)
    assert g.module.pulsed == []
    assert g.rows == []


async def test_a_lane_with_no_loop_input_never_reverses() -> None:
    g = await lowered(watch=False)
    g.module.inputs[LOOP_INPUT] = True
    await g.clock.advance(1)
    assert g.module.pulsed == []


async def test_a_failed_logbook_row_still_leaves_the_barriers_up(
    caplog: pytest.LogCaptureFixture,
) -> None:
    g = await lowered(fail_record=True)
    with caplog.at_level(logging.WARNING):
        g.module.inputs[LOOP_INPUT] = True
        await g.clock.advance(1)
    assert g.module.pulsed == [1, 3]
    assert "reversal not recorded" in caplog.text


class Flaky(NoInputs):
    """Relays that fail as many times as told, then answer; every try is noted."""

    def __init__(self, clock: FakeClock, fails: dict[int, int]) -> None:
        super().__init__(clock)
        self.fails, self.tried = fails, list[int]()

    async def pulse(self, coil: int, ms: int) -> None:
        self.tried.append(coil)
        if self.fails.get(coil, 0) > 0:
            self.fails[coil] -= 1
            raise OSError("io module unreachable")
        await super().pulse(coil, ms)


@dataclass
class Portal:
    """Lane A (IN-1) and B (OUT-1) on one portal, both listening to their commands."""

    clock: FakeClock
    bus: Bus
    module: Flaky
    a: LaneIo
    b: LaneIo

    def command(self, action: Literal["open", "close", "stop"], reason: str) -> None:
        self.bus.publish(self.a.lane.id, BARRIER_CMD, BarrierCmd(action=action, reason=reason))


@asynccontextmanager
async def portal(fails: dict[int, int]) -> AsyncIterator[Portal]:
    clock, bus = FakeClock(T0), Bus()
    module = Flaky(clock, fails)
    out = PORTAL.model_copy(update={"id": "OUT-1"})
    a = LaneIo(PORTAL, module, PULSE_MS, bus, clock, watch_loop=False)
    b = LaneIo(out, module, PULSE_MS, bus, clock, watch_loop=False)
    link_portals([a, b])
    running = [asyncio.create_task(io.run()) for io in (a, b)]
    await clock.advance(0.05)
    yield Portal(clock, bus, module, a, b)
    for task in running:
        task.cancel()


ALWAYS = 1000


async def test_a_raise_that_failed_is_tried_again_for_the_failed_barrier_only() -> None:
    async with portal({3: 2}) as p:
        with p.bus.subscribe(LANE.id, BARRIER_STATE) as barrier:
            p.command("open", "PASS_AUTO")
            await p.clock.advance(5)
            assert p.module.tried == [1, 3, 3, 3]
            states = [barrier.get_nowait().state for _ in range(barrier.qsize())]
            assert states == ["fault", "fault", "open"]


async def test_a_raise_is_given_up_after_its_time_and_never_comes_later() -> None:
    async with portal({1: ALWAYS, 3: ALWAYS}) as p:
        p.command("open", "PASS_AUTO")
        await p.clock.advance(RAISE_RETRY_S + 1)
        tried = len(p.module.tried)
        assert tried > 2
        p.module.fails.clear()  # the board is back, too late for this truck
        await p.clock.advance(60)
        assert len(p.module.tried) == tried


@pytest.mark.parametrize(("action", "reason"), [("close", "LEFT"), ("stop", "RESET")])
async def test_a_pass_that_ended_stops_its_raise(
    action: Literal["close", "stop"], reason: str
) -> None:
    """The truck left or the gate keeper pressed Reset: the barrier must not rise by itself."""
    async with portal({1: 1, 3: 1}) as p:
        p.command("open", "PASS_AUTO")
        await p.clock.advance(0.5)
        p.command(action, reason)
        await p.clock.advance(60)
        assert p.module.tried == [1, 3, *([2, 4] if action == "close" else [])]


async def test_a_raise_that_waited_its_turn_is_dropped_once_its_pass_ended() -> None:
    async with portal({}) as p:
        pressing = asyncio.create_task(p.b.open("left", claim=False))  # holds the portal
        await p.clock.advance(0.1)
        p.command("open", "PASS_AUTO")
        p.command("stop", "RESET")
        await p.clock.advance(60)
        assert await pressing
        assert p.module.tried == [1]


async def test_a_hand_lowering_stops_a_raise_still_being_tried() -> None:
    async with portal({1: ALWAYS, 3: ALWAYS}) as p:
        p.command("open", "PASS_AUTO")
        await p.clock.advance(0.5)
        lowering = asyncio.create_task(p.b.close())
        await p.clock.advance(60)
        assert await lowering is None  # nothing was raised: lane A holds nothing
        assert p.module.tried == [1, 3, 2, 4]


async def test_a_second_emergency_raise_keeps_its_hold_when_the_first_one_fails() -> None:
    async with portal({1: 1, 3: 1}) as p:
        first = asyncio.create_task(_move(p.a, "open", "both", emergency=True))
        await p.clock.advance(0.5)
        second = asyncio.create_task(_move(p.a, "open", "both", emergency=True))
        await p.clock.advance(5)
        assert (await first, await second) == ("FAULT", "done")
        assert p.a.emergency() is not None  # up, and no truck leaving lowers it
        p.command("close", "LEFT")
        await p.clock.advance(5)
        assert p.module.tried == [1, 3, 1, 3]


async def test_the_other_lane_does_not_lower_during_a_raise_being_tried() -> None:
    async with portal({1: 1, 3: 1}) as p:
        p.command("open", "PASS_AUTO")
        await p.clock.advance(0.5)
        lowering = asyncio.create_task(p.b.close(auto=True))
        await p.clock.advance(5)
        assert await lowering == "PORTAL_BUSY"
        assert p.module.tried == [1, 3, 1, 3]


async def test_a_failed_lowering_is_not_tried_again() -> None:
    async with portal({2: 1, 4: 1}) as p:
        p.command("close", "LEFT")
        await p.clock.advance(60)
        assert p.module.tried == [2, 4]


async def test_a_failed_move_waits_for_its_other_barrier() -> None:
    """A slow pulse left behind by its neighbour's failure must not raise a barrier later."""
    clock, bus = FakeClock(T0), Bus()
    module = Flaky(clock, {2: 1})
    a = LaneIo(PORTAL, module, PULSE_MS, bus, clock, watch_loop=False)
    lowering = asyncio.create_task(a.close())
    await clock.advance(0.25)
    assert not lowering.done()
    await clock.advance(0.5)
    assert await lowering == "FAULT"


# --- A5-F2: the loop is watched from before the first lowering, and read again before the second


async def portal_lowering(
    module: Recorded, clock: FakeClock, bus: Bus, reverse_s: float = 6
) -> tuple[LaneIo, LaneIo, asyncio.Task[Any]]:
    """IN-1 and OUT-1 on one portal and one loop (pc-spbe-01); IN-1 starts lowering at once."""
    a, b = (
        LaneIo(
            PORTAL.model_copy(update={"id": lane}), module, PULSE_MS, bus, clock, True, reverse_s
        )
        for lane in ("IN-1", "OUT-1")
    )
    link_portals([a, b])
    return a, b, asyncio.create_task(a.close())


async def test_a_vehicle_during_the_first_arm_stops_the_second_and_raises_at_once() -> None:
    clock, bus = FakeClock(T0), Bus()
    module = Recorded(clock)
    a, b, closing = await portal_lowering(module, clock, bus)
    with bus.subscribe(LANE.id, ALERT) as alerts:
        await clock.advance(0.1)  # arm 1's pulse is still running
        module.inputs[LOOP_INPUT] = True
        await clock.advance(0.05)
        at_once = list(module.pulsed)
        await clock.advance(20)
        codes = [alerts.get_nowait().code for _ in range(alerts.qsize())]

    assert at_once == [2, 1, 3]  # arm 2 never told to go down
    assert await closing == "LOOP_OCCUPIED"
    # raised once more: the cut lowering may still have reached the board late
    assert module.pulsed == [2, 1, 3, 1, 3] and codes == ["BARRIER_REVERSED"]
    assert a.position() == b.position() == "open"


@pytest.mark.parametrize("presser", [0, 1])
async def test_a_hand_raise_cuts_a_running_lowering_and_the_lane_lives_on(presser: int) -> None:
    clock, bus = FakeClock(T0), Bus()
    module = Recorded(clock)
    a, b, closing = await portal_lowering(module, clock, bus)
    await clock.advance(2)
    await closing
    module.pulsed.clear()
    running = asyncio.create_task(a.run())
    await clock.advance(0.1)
    close = BarrierCmd(action="close", reason="LEFT")
    bus.publish("IN-1", BARRIER_CMD, close)
    await clock.advance(0.1)  # arm 1's pulse is still running
    naik = asyncio.create_task((a, b)[presser].open(claim=False))
    await clock.advance(0.1)
    at_once = list(module.pulsed)
    await clock.advance(5)

    assert at_once == [2, 1, 3] and await naik
    assert not running.done() and a.position() == "open"
    module.pulsed.clear()
    bus.publish("IN-1", BARRIER_CMD, close)
    await clock.advance(2)
    assert module.pulsed == [2, 4]  # the lane still carries out its commands
    running.cancel()


async def test_who_hears_the_barrier_moved_finds_it_left_up_already() -> None:
    """The tablet's red line must not wait for a tick: the portal's lock goes a moment later."""
    clock, bus = FakeClock(T0), Bus()
    a, b, closing = await portal_lowering(Recorded(clock), clock, bus)
    await clock.advance(2)
    await closing
    heard: list[tuple[str, bool, bool]] = []
    publish = bus.publish

    def spy(lane: str, topic: Any, payload: Any) -> None:
        publish(lane, topic, payload)
        if topic is BARRIER_STATE:
            heard.append((payload.state, a.left_up(), b.left_up()))

    bus.publish = spy  # type: ignore[method-assign]
    raising = asyncio.create_task(a.open(claim=False))
    await clock.advance(1)
    await raising

    assert heard == [("open", True, True)]


async def test_the_portal_counts_as_moving_until_its_watch_is_over() -> None:
    clock, bus = FakeClock(T0), Bus()
    a, b, closing = await portal_lowering(Recorded(clock), clock, bus)
    await clock.advance(0.1)
    lowering = (a.moving(), b.moving())
    await clock.advance(2)
    await closing
    watched = (a.moving(), b.moving())
    await clock.advance(7)

    assert lowering == watched == (True, True)
    assert (a.moving(), b.moving()) == (False, False)


@pytest.mark.parametrize("blind", [False, True])
async def test_the_loop_is_read_again_before_the_second_arm(blind: bool) -> None:
    """Without the watch too (reverse_s 0): occupied or unreadable, the second arm stays up."""
    clock, bus = FakeClock(T0), Bus()
    module = Recorded(clock)
    _, _, closing = await portal_lowering(module, clock, bus, reverse_s=0)
    await clock.advance(0.1)
    if blind:
        module.dead.add(LOOP_INPUT)
    else:
        module.inputs[LOOP_INPUT] = True
    await clock.advance(5)

    assert await closing == ("LOOP_UNREADABLE" if blind else "LOOP_OCCUPIED")
    assert module.pulsed == [2, 1, 3]


# --- A5-F3: closed only once a lowering was answered


async def test_the_arms_count_as_closed_only_once_the_lowering_was_answered() -> None:
    clock, bus = FakeClock(T0), Bus()
    module = Recorded(clock)
    a, b, closing = await portal_lowering(module, clock, bus, reverse_s=0)
    start = a.position()  # the edge restarted: nobody knows
    await clock.advance(0.6)
    half, moving = a.position(), a.left_up()
    await clock.advance(1)
    await closing
    assert (start, half, moving) == ("unknown", "unknown", False)
    assert (a.position(), b.position()) == ("closed", "closed")
    assert not a.left_up() and not b.left_up()

    raising = asyncio.create_task(a.open())
    await clock.advance(1)
    await raising
    running = [asyncio.create_task(io.run()) for io in (a, b)]
    module.inputs[LOOP_INPUT] = True
    await clock.advance(1)
    module.inputs[LOOP_INPUT] = False  # a clear loop lowers nothing on a gate with close_coils
    await clock.advance(1)
    for task in running:
        task.cancel()
    assert (a.position(), b.position()) == ("open", "open") and b.left_up()

    one = asyncio.create_task(a.close("left"))
    await clock.advance(1)
    await one
    assert a.position() == "open"  # the other arm is still up


async def test_a_lowering_nobody_answered_is_not_closed() -> None:
    clock, bus = FakeClock(T0), Bus()
    module = Recorded(clock)
    module.lost = (4,)
    a, b, closing = await portal_lowering(module, clock, bus, reverse_s=0)
    await clock.advance(2)
    assert await closing == "FAULT"
    assert a.position() == b.position() == "fault" and b.left_up()


async def test_a_gate_that_closes_by_itself_has_no_position(gate: Gate) -> None:
    assert gate.io.position() is None and not gate.io.left_up()


# --- A5-F4: an ended pass lets go of the portal


async def test_reset_lets_go_of_the_portal() -> None:
    async with portal({}) as p:
        p.command("open", "PASS_AUTO")
        await p.clock.advance(1)
        p.command("stop", "RESET")
        await p.clock.advance(0.1)
        lowering = asyncio.create_task(p.b.close())
        await p.clock.advance(2)
        assert await lowering is None
        assert p.module.tried == [1, 3, 2, 4]


async def test_an_automatic_close_on_an_unreadable_loop_lets_go_of_the_portal() -> None:
    clock, bus = FakeClock(T0), Bus()
    module = Recorded(clock)
    a, b, closing = await portal_lowering(module, clock, bus)
    await clock.advance(2)
    await closing
    raising = asyncio.create_task(b.open())
    await clock.advance(1)
    await raising
    module.dead.add(LOOP_INPUT)
    refused = await b.close(auto=True)
    module.dead.clear()
    lowering = asyncio.create_task(a.close())
    await clock.advance(2)

    assert refused == "LOOP_UNREADABLE" and await lowering is None

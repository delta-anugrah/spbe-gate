"""A lane's loop and barrier (SPEC-EDGE §3.2, §3.4) on the sim IO module and a fake clock: the
loop debounce, the open pulse, and the safety rule (hard rule 3): never close onto a vehicle."""

import asyncio
import logging
from collections.abc import Coroutine
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Literal

import pytest

from spbe_edge.bus import Bus
from spbe_edge.clock import FakeClock
from spbe_edge.config import LaneConfig, load_config
from spbe_edge.devices.io import LaneIo, wire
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

    async def read_input(self, idx: int, fresh: bool = False) -> bool:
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

        assert not closed
        assert gate.module.coils[COIL] is True
        assert alerts.get_nowait().code == "BARRIER_CLOSE_BLOCKED"
        assert barrier.empty()
        assert "close refused" in caplog.text


async def test_close_goes_ahead_on_a_clear_loop(gate: Gate) -> None:
    gate.module.coils[COIL] = True
    with gate.bus.subscribe(LANE.id, BARRIER_STATE) as barrier:
        closed = await gate.io.close()

        assert closed
        assert gate.module.coils[COIL] is False
        assert barrier.get_nowait().state == "closed"


async def test_close_is_refused_when_the_loop_cannot_be_read() -> None:
    gate = gate_with(DeadModule)
    gate.module.coils[COIL] = True
    with gate.bus.subscribe(LANE.id, ALERT) as alerts:
        closed = await gate.io.close()
        again = await gate.io.close()

        assert not closed and not again
        assert gate.module.coils[COIL] is True
        codes = [alerts.get_nowait().code for _ in range(3)]
        assert codes == ["IO_UNREACHABLE", "BARRIER_CLOSE_BLOCKED", "BARRIER_CLOSE_BLOCKED"]
        assert alerts.empty()  # one IO_UNREACHABLE per outage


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

    assert not settling
    assert settled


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
        await gate.io.open()
        alive = not running.done()
        running.cancel()

        assert alive
        assert barrier.get_nowait().state == "fault"
        assert loop.get_nowait().state == "occupied"  # unreadable counts as occupied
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
    assert await lane_io.close()
    assert not any(module.coils.values())  # close sets every coil off


PORTAL = LANE.model_copy(
    update={"io": LANE.io.model_copy(update={"barrier_coils": [1, 3], "close_coils": [2, 4]})}
)


class NoInputs(SimIoModule):
    """A relay board: no loop input to read."""

    async def read_input(self, idx: int, fresh: bool = False) -> bool:
        raise NotImplementedError


@pytest.mark.parametrize(("which", "coils"), [("both", {2, 4}), ("left", {2}), ("right", {4})])
async def test_close_pulses_the_chosen_lowering_relays(which: Barriers, coils: set[int]) -> None:
    clock, bus = FakeClock(T0), Bus()
    module = SimIoModule(clock)
    lane_io = LaneIo(PORTAL, module, PULSE_MS, bus, clock)
    closing = asyncio.create_task(lane_io.close(which))
    await clock.advance(0.25)
    during = {c for c, on in module.coils.items() if on}
    await clock.advance(0.25)
    assert await closing
    assert during == coils
    assert not any(module.coils.values())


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
        await clock.advance(0.6)
        return await task

    with bus.subscribe(LANE.id, ALERT) as alerts:
        await done(a.open())
        await done(b.open())
        assert await done(a.close()) is False
        assert "OUT-1" in alerts.get_nowait().message
        assert await done(b.close()) is True


async def test_one_loop_under_a_shared_portal_is_one_debounced_loop_for_both_lanes() -> None:
    """IN-1 and OUT-1 on one loop input (one detector under the portal): one watcher publishes
    the same loop on both lanes, and neither closes onto the truck."""
    clock, bus = FakeClock(T0), Bus()
    module = SimIoModule(clock)
    a = LaneIo(PORTAL, module, PULSE_MS, bus, clock)
    b = LaneIo(PORTAL.model_copy(update={"id": "OUT-1"}), module, PULSE_MS, bus, clock)
    wire([a, b])
    with bus.subscribe(LANE.id, LOOP) as on_in, bus.subscribe("OUT-1", LOOP) as on_out:
        running = [asyncio.create_task(io.run()) for io in (a, b)]
        await clock.advance(0.05)
        module.inputs[LOOP_INPUT] = True
        await clock.advance(0.3)
        refused = not await b.close()  # the follower reads the loop itself too
        module.inputs[LOOP_INPUT] = False
        await clock.advance(0.3)
        for task in running:
            task.cancel()

        seen_in = [(e.state, e.ts) for e in (on_in.get_nowait() for _ in range(3))]
        seen_out = [(e.state, e.ts) for e in (on_out.get_nowait() for _ in range(3))]
        assert seen_in == seen_out == [("clear", T0), ("occupied", at(0.3)), ("clear", at(0.6))]
        assert on_in.empty() and on_out.empty()
        assert refused and (a.loop_peers, b.loop_peers) == ([b], [])
        closing = asyncio.create_task(b.close())
        await clock.advance(0.6)
        assert await closing  # clear and settled


class Flaky(SimIoModule):
    """A module that can drop off the network; it records each loop read and each pulse."""

    def __init__(self, clock: FakeClock) -> None:
        super().__init__(clock)
        self.dead: Exception | None = None
        self.reads: list[bool] = []  # each read's fresh
        self.pulsed: list[int] = []

    async def read_input(self, idx: int, fresh: bool = False) -> bool:
        self.reads.append(fresh)
        if self.dead is not None:
            raise self.dead
        return await super().read_input(idx)

    async def pulse(self, coil: int, ms: int) -> None:
        self.pulsed.append(coil)
        await super().pulse(coil, ms)


def shared_loop() -> tuple[FakeClock, Bus, Flaky, LaneIo, LaneIo]:
    """IN-1 and OUT-1 under one portal on one loop input, IN-1 watching it for both."""
    clock, bus = FakeClock(T0), Bus()
    module = Flaky(clock)
    a = LaneIo(PORTAL, module, PULSE_MS, bus, clock)
    b = LaneIo(PORTAL.model_copy(update={"id": "OUT-1"}), module, PULSE_MS, bus, clock)
    wire([a, b])
    return clock, bus, module, a, b


def send(bus: Bus, action: Literal["open", "close"]) -> None:
    bus.publish(LANE.id, BARRIER_CMD, BarrierCmd(action=action, reason="test"))


async def test_an_unreadable_loop_is_published_occupied_on_both_lanes_until_it_reads() -> None:
    clock, bus, module, a, b = shared_loop()
    with (
        bus.subscribe(LANE.id, LOOP) as on_in,
        bus.subscribe("OUT-1", LOOP) as on_out,
        bus.subscribe("OUT-1", ALERT) as alerts,
    ):
        running = [asyncio.create_task(io.run()) for io in (a, b)]
        await clock.advance(0.05)  # clear at 0
        module.dead = OSError("wifi down")
        await clock.advance(0.1)  # poll at 0.1: unreadable, occupied at once
        module.dead = None
        await clock.advance(0.3)  # clear from 0.2, settled at 0.4
        for task in running:
            task.cancel()

        expected = [("clear", T0), ("occupied", at(0.1)), ("clear", at(0.4))]
        for loop in (on_in, on_out):
            assert [(e.state, e.ts) for e in (loop.get_nowait() for _ in range(3))] == expected
            assert loop.empty()
        assert alerts.get_nowait().code == "IO_UNREACHABLE"  # the follower hears it too


async def test_a_board_back_with_a_vehicle_on_the_loop_says_it_is_known() -> None:
    clock, bus, module, a, b = shared_loop()
    with bus.subscribe("OUT-1", LOOP) as on_out:
        running = [asyncio.create_task(io.run()) for io in (a, b)]
        await clock.advance(0.05)  # clear at 0
        module.dead = OSError("wifi down")
        await clock.advance(0.1)  # unreadable: occupied, unknown
        module.dead = None
        module.inputs[PORTAL.io.loop_input] = True  # back, and a truck really is there
        await clock.advance(0.1)
        for task in running:
            task.cancel()

        seen = [(e.state, e.unknown) for e in (on_out.get_nowait() for _ in range(3))]
        assert seen == [("clear", False), ("occupied", True), ("occupied", False)]
        assert on_out.empty()


async def test_a_close_refused_on_an_unreadable_loop_is_sent_once_the_loop_reads_clear() -> None:
    clock, bus, module, a, b = shared_loop()
    with bus.subscribe(LANE.id, ALERT) as alerts:
        running = [asyncio.create_task(io.run()) for io in (a, b)]
        await clock.advance(0.05)
        send(bus, "open")
        await clock.advance(0.6)  # raised: pulse 1 and 3
        module.dead = OSError("wifi down")
        await clock.advance(0.1)
        send(bus, "close")  # Reset/Selesai while the board is away
        await clock.advance(0.1)
        refused = sorted(module.pulsed)
        module.dead = None
        await clock.advance(1)  # clear settles at 1.1, then the lowering pulse
        for task in running:
            task.cancel()

        assert refused == [1, 3]
        assert sorted(module.pulsed[2:]) == [2, 4]  # lowered once
        codes = [alerts.get_nowait().code for _ in range(2)]
        assert codes == ["IO_UNREACHABLE", "BARRIER_CLOSE_BLOCKED"] and alerts.empty()


async def test_a_new_open_drops_a_close_still_waiting_for_the_loop() -> None:
    clock, bus, module, a, b = shared_loop()
    running = [asyncio.create_task(io.run()) for io in (a, b)]
    module.inputs[LOOP_INPUT] = True
    await clock.advance(0.05)
    send(bus, "close")  # refused: a truck on the loop
    await clock.advance(0.05)
    send(bus, "open")  # the next pass raises them again
    await clock.advance(0.6)
    module.inputs[LOOP_INPUT] = False
    await clock.advance(1)
    for task in running:
        task.cancel()

    assert sorted(module.pulsed) == [1, 3]  # never lowered onto the next pass


async def test_the_close_reads_the_loop_fresh() -> None:
    clock, bus, module, a, _ = shared_loop()
    closing = asyncio.create_task(a.close())
    await clock.advance(0.6)
    assert await closing
    assert module.reads == [True]


async def test_the_shared_watcher_outlives_a_failing_command(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    clock, bus, module, a, b = shared_loop()

    async def broken(which: Barriers = "both") -> None:
        raise RuntimeError("a bug in open")

    monkeypatch.setattr(a, "open", broken)
    with bus.subscribe("OUT-1", LOOP) as loop:
        running = [asyncio.create_task(io.run()) for io in (a, b)]
        await clock.advance(0.05)
        send(bus, "open")
        await clock.advance(0.1)
        module.inputs[LOOP_INPUT] = True
        await clock.advance(0.3)
        alive = not running[0].done()
        for task in running:
            task.cancel()

        assert alive
        assert [loop.get_nowait().state for _ in range(2)] == ["clear", "occupied"]


async def test_the_shared_watcher_outlives_a_failing_poll(monkeypatch: pytest.MonkeyPatch) -> None:
    clock, bus, module, a, b = shared_loop()
    real, calls = a._loop_is, []

    def once(occupied: bool, now: datetime) -> None:
        calls.append(occupied)
        if len(calls) == 1:
            raise RuntimeError("publish failed")
        real(occupied, now)

    monkeypatch.setattr(a, "_loop_is", once)
    with bus.subscribe("OUT-1", LOOP) as loop:
        running = [asyncio.create_task(io.run()) for io in (a, b)]
        await clock.advance(0.15)
        for task in running:
            task.cancel()

        assert (loop.get_nowait().state, loop.empty()) == ("clear", True)  # the next poll

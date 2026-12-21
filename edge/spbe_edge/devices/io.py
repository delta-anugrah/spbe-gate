"""A lane's loop and barrier on its IO module (SPEC-EDGE §3.2, §3.4), whatever the IO driver. The
loop input is polled every 100 ms and published on `loop` once a new value held for 200 ms. The
barrier opens with a pulse and closes by itself once the loop is clear (OQ #4), or with a pulse on
its lowering relay (close_coils). A close is refused while the loop is occupied, still settling,
or unreadable: hard rule 3, checked here again after the orchestrator."""

import asyncio
import logging
from collections.abc import Awaitable, Coroutine, Iterable
from datetime import datetime, timedelta
from typing import Any, Literal

from spbe_edge.bus import Bus
from spbe_edge.clock import Clock
from spbe_edge.config import LaneConfig
from spbe_edge.devices.base import FreshInput, IoModule
from spbe_edge.topics import (
    ALERT,
    BARRIER_CMD,
    BARRIER_STATE,
    LOOP,
    Alert,
    Barriers,
    BarrierState,
    LoopState,
    chosen_coils,
)

POLL_S = 0.1
DEBOUNCE = timedelta(milliseconds=200)
log = logging.getLogger(__name__)


def link_portals(ios: Iterable["LaneIo"]) -> None:
    """Lanes on the same module and raise relays share one portal (config allows it only with
    the same relays); each then refuses a close while another still uses it. Again after the
    Palang tab changes a lane's relays."""
    portals: dict[tuple[str, tuple[int, ...]], list[LaneIo]] = {}
    for io in ios:
        portals.setdefault((io.lane.io.module, tuple(io.lane.io.barrier_coils)), []).append(io)
    for members in portals.values():
        for io in members:
            io.sharing = [o for o in members if o is not io]


async def _all(actions: list[Coroutine[Any, Any, None]]) -> None:
    """Drive the barriers together: two side by side open in the same pulse."""
    await asyncio.gather(*actions)


class LaneIo:
    def __init__(
        self,
        lane: LaneConfig,
        module: IoModule,
        pulse_ms: int,
        bus: Bus,
        clock: Clock,
        watch_loop: bool = True,  # False: a relay board, no inputs; the tablet is the loop
    ) -> None:
        self._lane, self._module, self._pulse_ms = lane, module, pulse_ms
        self._watch_loop = watch_loop
        self._bus, self._clock = bus, clock
        self._occupied: bool | None = None  # the loop as last published; None before a read
        self._loop_at: datetime | None = None  # when it was last published
        self._barrier = "closed"
        self._unreadable = False  # the last read of the loop failed
        self._holds = False  # this lane raised the barriers and has not let them go yet
        self.sharing: list[LaneIo] = []  # the other lanes on the same portal (link_portals)

    @property
    def lane(self) -> LaneConfig:
        return self._lane

    def loop_view(self) -> tuple[bool, bool | None, bool, datetime | None]:
        """For the Perangkat page's tab Loop: (watched, occupied, unreadable, since)."""
        return self._watch_loop, self._occupied, self._unreadable, self._loop_at

    async def run(self) -> None:
        """Watch the loop and carry out the lane's barrier/cmd, until cancelled."""
        with self._bus.subscribe(self._lane.id, BARRIER_CMD) as commands:
            async with asyncio.TaskGroup() as tasks:
                if self._watch_loop:
                    tasks.create_task(self._watch())
                async for cmd in commands:
                    if cmd.action == "open":
                        await self.open(cmd.which)
                    else:
                        await self.close(cmd.which)

    async def open(self, which: Barriers = "both") -> None:
        coils = chosen_coils(self._lane.io.barrier_coils, which)
        pulses = [self._module.pulse(c, self._pulse_ms) for c in coils]
        self._holds = await self._drive(_all(pulses), "open")

    async def close(self, which: Barriers = "both") -> bool:
        """Close the barriers, never onto a vehicle. A lane with no loop input (a relay board)
        has the tablet's leave as its loop: nothing here to read."""
        if self._watch_loop and not await self._loop_clear():
            return False
        self._holds = False
        if busy := [o._lane.id for o in self.sharing if o._holds or o._occupied]:
            # IN and OUT share the portal: the other lane's truck may still be under it
            self._blocked(f"barrier close refused: lane {', '.join(busy)} still uses it")
            return False
        io = self._lane.io
        if io.close_coils:  # the lowering relays, pulsed like the raise
            coils = chosen_coils(io.close_coils, which)
            pulses = [self._module.pulse(c, self._pulse_ms) for c in coils]
            return await self._drive(_all(pulses), "closed")
        offs = [self._module.set_coil(c, False) for c in io.barrier_coils]
        return await self._drive(_all(offs), "closed")

    async def _loop_clear(self) -> bool:
        """The loop read clear now (afresh, past a module's cache) and as last published; else
        BARRIER_CLOSE_BLOCKED."""
        raw = await self._loop(fresh=True)
        if raw is not False or self._occupied:
            self._blocked("barrier close refused: the loop is not clear")
            return False
        return True

    def _blocked(self, message: str) -> None:
        log.warning("lane %s: %s", self._lane.id, message)
        alert = Alert(
            ts=self._clock.now(), code="BARRIER_CLOSE_BLOCKED", message=message, severity="warning"
        )
        self._bus.publish(self._lane.id, ALERT, alert)

    async def _drive(self, action: Awaitable[None], after: Literal["open", "closed"]) -> bool:
        try:
            await action
        except Exception:  # the module's own errors: the lane hears a fault and carries on
            log.exception("lane %s: barrier %s failed", self._lane.id, after)
            self._state("fault")
            return False
        self._state(after)
        return True

    def _state(self, state: Literal["open", "closed", "fault"]) -> None:
        self._barrier = state
        now = self._clock.now()
        self._bus.publish(self._lane.id, BARRIER_STATE, BarrierState(ts=now, state=state))

    async def _loop(self, fresh: bool = False) -> bool | None:
        """The loop input now; None if the module cannot be read (one warning per outage)."""
        idx, module = self._lane.io.loop_input, self._module
        try:
            if fresh and isinstance(module, FreshInput):
                raw = await module.read_input_now(idx)
            else:
                raw = await module.read_input(idx)
        except Exception:  # unreadable counts as occupied for a close; the watch goes on
            if not self._unreadable:
                log.warning("lane %s: loop input unreadable", self._lane.id, exc_info=True)
                alert = Alert(
                    ts=self._clock.now(),
                    code="IO_UNREACHABLE",
                    message=f"io module {self._lane.io.module} unreachable: loop unknown",
                    severity="critical",
                )
                self._bus.publish(self._lane.id, ALERT, alert)
            self._unreadable = True
            return None
        self._unreadable = False
        return raw

    async def _watch(self) -> None:
        since: datetime | None = None  # when the input first read other than the published loop
        while True:
            raw, now = await self._loop(), self._clock.now()
            if raw is None or raw == self._occupied:
                since = None
            else:
                since = since or now
                if self._occupied is None or now - since >= DEBOUNCE:
                    since = None
                    self._loop_is(raw, now)
            await self._clock.sleep(POLL_S)

    def _loop_is(self, occupied: bool, now: datetime) -> None:
        self._occupied, self._loop_at = occupied, now
        state: Literal["occupied", "clear"] = "occupied" if occupied else "clear"
        self._bus.publish(self._lane.id, LOOP, LoopState(ts=now, state=state))
        if not occupied and self._barrier == "open":
            self._holds = False
            self._state("closed")  # it closes by itself once the loop is clear (§3.4, OQ #4)

"""A lane's loop and barrier on its IO module (SPEC-EDGE §3.2, §3.4), whatever the IO driver. The
loop input is polled every 100 ms and published on `loop` once a new value held for 200 ms. The
barrier opens with a pulse and closes by itself once the loop is clear (OQ #4), or with a pulse on
its lowering relay (close_coils). A close is refused while the loop is occupied, still settling,
or unreadable: hard rule 3, checked here again after the orchestrator. Every lowering, automatic or
by hand (Perangkat, Palang Darurat), goes through LaneIo.close. Palang Darurat's hold (in memory,
per portal) skips the orchestrator's automatic close until it ends. For reverse_s after a lowering,
a loop of the portal going occupied raises the just-lowered barriers at once: the first raw read,
polled every REVERSE_POLL_S, no debounce; also when the lowering failed, since a pulse whose answer
was lost may have landed. A raise that fails is tried again for RAISE_RETRY_S, only
while nothing newer was asked of the portal; a lowering is never tried again by itself."""

import asyncio
import logging
from collections.abc import Awaitable, Callable, Coroutine, Iterable
from datetime import datetime, timedelta
from typing import Any, Literal

from spbe_edge.bus import Bus, Subscription
from spbe_edge.clock import Clock
from spbe_edge.config import LaneConfig
from spbe_edge.devices.base import FreshInput, IoModule
from spbe_edge.topics import (
    ALERT,
    BARRIER_CMD,
    BARRIER_STATE,
    LOOP,
    Alert,
    BarrierCmd,
    Barriers,
    BarrierState,
    LoopState,
    chosen_coils,
)

# why a close was refused; None from close() means the barriers went down
CloseRefusal = Literal["LOOP_OCCUPIED", "LOOP_UNREADABLE", "PORTAL_BUSY", "FAULT"]
POLL_S = 0.1
DEBOUNCE = timedelta(milliseconds=200)
REVERSE_POLL_S = 0.02  # an ESP32's read_input is its cache, which its pushes update: no HTTP
RAISE_RETRY_S = 10.0  # a failed raise starts no new try after this: the truck may be gone by then
RAISE_GAP_S = 1.0  # between two tries of a raise
# a reversal for the logbook: (lane id, gate_events BARRIER payload); api/lanes.py writes the row
Recorder = Callable[[str, dict[str, str | None]], Awaitable[None]]
log = logging.getLogger(__name__)


def link_portals(ios: Iterable["LaneIo"]) -> None:
    """Lanes on the same module and raise relays share one portal (config allows it only with
    the same relays); each then refuses a close while another still uses it. Again after the
    Palang tab changes a lane's relays."""
    portals: dict[tuple[str, tuple[int, ...]], list[LaneIo]] = {}
    for io in ios:
        portals.setdefault((io.lane.io.module, tuple(io.lane.io.barrier_coils)), []).append(io)
    for members in portals.values():
        lock = asyncio.Lock()  # one move at a time on a portal: its check and pulse together
        for io in members:
            io.sharing = [o for o in members if o is not io]
            io.portal_lock = lock


async def _all(actions: list[Coroutine[Any, Any, None]]) -> None:
    """Drive the barriers together: two side by side open in the same pulse. Waits for all of them
    even when one fails: a pulse left running could move a barrier after a later command."""
    for result in await asyncio.gather(*actions, return_exceptions=True):
        if isinstance(result, BaseException):
            raise result


class LaneIo:
    def __init__(
        self,
        lane: LaneConfig,
        module: IoModule,
        pulse_ms: int,
        bus: Bus,
        clock: Clock,
        watch_loop: bool = True,  # False: a relay board, no inputs; the tablet is the loop
        reverse_s: float = 0,  # 0: no reversal (timeouts.barrier_reverse_s)
        record: Recorder | None = None,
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
        self.portal_lock = asyncio.Lock()  # shared by the portal's lanes (link_portals)
        self.fault: Exception | None = None  # the last failed move's error, for the page's code
        self._emergency: datetime | None = None  # Palang Darurat's hold, from when
        self._reverse_s, self._record = reverse_s, record
        self._reverse: asyncio.Task[None] | None = None  # the watch after the last lowering
        self._presses = 0  # moves asked of the portal by hand or a reversal: each ends a retry

    @property
    def lane(self) -> LaneConfig:
        return self._lane

    def loop_view(self) -> tuple[bool, bool | None, bool, datetime | None]:
        """For the Perangkat page's tab Loop: (watched, occupied, unreadable, since)."""
        return self._watch_loop, self._occupied, self._unreadable, self._loop_at

    def loop_lost(self) -> bool:
        """The lane has a loop input and its last read failed."""
        return self._watch_loop and self._unreadable

    def blind(self) -> bool:
        """A lane of this portal has no loop input: a lowering here sees no truck under it."""
        return not all(io._watch_loop for io in (self, *self.sharing))

    def emergency(self) -> datetime | None:
        """Since when Palang Darurat holds this lane's portal (any lane of it); None: not held."""
        return min((io._emergency for io in (self, *self.sharing) if io._emergency), default=None)

    def hold(self) -> None:
        if self.emergency() is None:
            self._emergency = self._clock.now()

    def end_hold(self) -> None:
        for io in (self, *self.sharing):
            io._emergency = None

    async def run(self) -> None:
        """Watch the loop and carry out the lane's barrier/cmd, until cancelled."""
        with self._bus.subscribe(self._lane.id, BARRIER_CMD) as commands:
            async with asyncio.TaskGroup() as tasks:
                if self._watch_loop:
                    tasks.create_task(self._watch())
                async for cmd in commands:
                    if cmd.action == "open":
                        await self.open(cmd.which, commands=commands)
                    elif cmd.action == "close":  # "stop" only had to end the raise before it
                        await self.close(cmd.which, auto=cmd.reason == "LEFT")

    async def open(
        self,
        which: Barriers = "both",
        claim: bool = True,
        commands: Subscription[BarrierCmd] | None = None,
    ) -> bool:
        """Raise the barriers (never checks the loop: raising hurts no one); False: a fault.
        claim=False (a hand press): the portal stays free for the other lane, whose own loop is
        still checked. commands: the lane's own, waiting behind this automatic raise."""
        if self._reverse is not asyncio.current_task():
            self._stop_reverse()  # going up anyway: nothing left to reverse
        if commands is None:
            self._newer()
        presses = self._presses
        async with self.portal_lock:
            if commands and not commands.empty():
                return False  # its pass ended while it waited for the portal
            done = await self._raise(
                chosen_coils(self._lane.io.barrier_coils, which),
                lambda: self._presses != presses or bool(commands and not commands.empty()),
            )
            if claim:
                self._holds = done
        return done

    async def _raise(self, left: list[int], stale: Callable[[], bool]) -> bool:
        """Pulse the raise relays, those that failed again until RAISE_RETRY_S, unless `stale`: a
        newer move, or the pass is over. Under the portal's lock, so the other lane cannot lower
        in between. A pulse that did land but whose answer was lost only raises once more."""

        async def pulse(coil: int) -> None:
            await self._module.pulse(coil, self._pulse_ms)
            left.remove(coil)

        until = self._clock.now() + timedelta(seconds=RAISE_RETRY_S)
        while not await self._drive(_all([pulse(c) for c in left]), "open"):
            await self._clock.sleep(RAISE_GAP_S)
            if stale() or self._clock.now() >= until:
                log.warning("lane %s: barrier raise given up", self._lane.id)
                return False
        return True

    def _newer(self) -> None:
        for io in (self, *self.sharing):
            io._presses += 1

    async def close(self, which: Barriers = "both", auto: bool = False) -> CloseRefusal | None:
        """Close the barriers, never onto a vehicle; None once down (or, auto: the orchestrator's
        LEFT close, skipped under Palang Darurat's hold), else why not. A lane with no loop input
        (a relay board) has the tablet's leave as its loop: nothing here to read."""
        if not auto:
            self._newer()
        async with self.portal_lock:  # the hold is judged under the lock an emergency raise takes
            if auto and (since := self.emergency()):
                log.warning(
                    "lane %s: automatic close skipped, emergency hold since %s",
                    self._lane.id,
                    since.isoformat(),
                )
                return None
            if refused := await self._close_check(auto):
                return refused
            return await self._lower(which)

    async def _close_check(self, auto: bool) -> CloseRefusal | None:
        if self._watch_loop and (refused := await self._loop_clear()):
            return refused
        if auto:  # this lane's pass is over: it lets go, and the last lane to let go lowers
            self._holds = False
        # the other lane's truck may be under the shared portal: read its loop afresh, not cached
        busy = []
        for o in self.sharing:
            state = await o._loop_state() if o._watch_loop else None
            if state == "LOOP_UNREADABLE":
                self._blocked(f"barrier close refused: lane {o._lane.id}'s loop cannot be read")
                return "LOOP_UNREADABLE"
            if o._holds or state:
                busy.append(o._lane.id)
        if busy:
            self._blocked(f"barrier close refused: lane {', '.join(busy)} still uses it")
            return "PORTAL_BUSY"
        return None

    async def _lower(self, which: Barriers) -> CloseRefusal | None:
        self._holds = False  # only now: a refused close keeps this lane's claim
        io = self._lane.io
        if io.close_coils:  # the lowering relays, pulsed like the raise
            coils = chosen_coils(io.close_coils, which)
            moves = [self._module.pulse(c, self._pulse_ms) for c in coils]
        else:
            moves = [self._module.set_coil(c, False) for c in io.barrier_coils]
        done = await self._drive(_all(moves), "closed")
        # also after a fault: a pulse whose answer was lost may be lowering the barriers
        loops = [o for o in (self, *self.sharing) if o._watch_loop]
        if self._reverse_s > 0 and loops:
            self._stop_reverse()
            # starts once close() lets go of the portal lock, which the raise then takes
            self._reverse = asyncio.create_task(self._reverse_on_loop(which, loops))
        return None if done else "FAULT"

    def _stop_reverse(self) -> None:
        if self._reverse is not None:
            self._reverse.cancel()
            self._reverse = None

    async def _reverse_on_loop(self, which: Barriers, loops: list["LaneIo"]) -> None:
        """Watch the portal's loops for reverse_s; the first occupied read raises the barriers
        (once, never through the close check) and is an alert and a logbook row."""
        end = self._clock.now() + timedelta(seconds=self._reverse_s)
        while self._clock.now() < end:
            for o in loops:
                if await o._loop():  # unreadable (None) is no truck seen: nothing to raise for
                    self._reverse = None  # from here no open or lowering cancels it mid-pulse
                    await self._reversed(which, o)
                    return
            await self._clock.sleep(REVERSE_POLL_S)

    async def _reversed(self, which: Barriers, by: "LaneIo") -> None:
        done = await self.open(which, claim=False)  # first: every millisecond counts
        message = f"barrier raised again: lane {by._lane.id}'s loop occupied while lowering"
        log.warning("lane %s: %s", self._lane.id, message)
        alert = Alert(
            ts=self._clock.now(), code="BARRIER_REVERSED", message=message, severity="critical"
        )
        self._bus.publish(self._lane.id, ALERT, alert)
        if self._record is None:
            return
        payload: dict[str, str | None] = {
            "action": "open",
            "basis": "REVERSE",
            "which": which,
            "loop_lane": by._lane.id,
            "result": "done" if done else "FAULT",
        }
        try:
            await self._record(self._lane.id, payload)
        except Exception:  # the barrier is already up: a lost row must not undo that
            log.exception("lane %s: barrier reversal not recorded", self._lane.id)

    async def _loop_clear(self) -> CloseRefusal | None:
        """None if the loop read clear now (afresh, past a module's cache) and as last
        published; else why not, and BARRIER_CLOSE_BLOCKED."""
        state = await self._loop_state()
        if state == "LOOP_UNREADABLE":
            self._blocked("barrier close refused: the loop cannot be read")
        elif state:
            self._blocked("barrier close refused: the loop is not clear")
        return state

    async def _loop_state(self) -> Literal["LOOP_OCCUPIED", "LOOP_UNREADABLE"] | None:
        """The loop read afresh and as last published: None only if both say clear (a fresh
        clear read before the first published one counts: the watch has just started)."""
        raw = await self._loop(fresh=True)
        if raw is None:  # unreadable counts as occupied
            return "LOOP_UNREADABLE"
        return "LOOP_OCCUPIED" if raw or self._occupied else None

    def _blocked(self, message: str) -> None:
        log.warning("lane %s: %s", self._lane.id, message)
        alert = Alert(
            ts=self._clock.now(), code="BARRIER_CLOSE_BLOCKED", message=message, severity="warning"
        )
        self._bus.publish(self._lane.id, ALERT, alert)

    async def _drive(self, action: Awaitable[None], after: Literal["open", "closed"]) -> bool:
        try:
            await action
        except Exception as e:  # the module's own errors: the lane hears a fault and carries on
            log.exception("lane %s: barrier %s failed", self._lane.id, after)
            self.fault = e
            self._state("fault")
            return False
        self.fault = None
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

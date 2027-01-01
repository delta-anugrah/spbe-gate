"""Every event of the gate, recorded beside the lanes for the cloud (`site_events`, switch
`event_log`; design 2026-12-29-gate-events).

It only listens: what the bus tells is taken at once into memory, and once a second one short
transaction copies the rows the gate wrote itself (barrier, HOLD, tailgate, devices), stores all of
it and judges the vehicles that have gone (passages.py). It may lose an event; it never holds up a
lane, the bus or the start. Every row is made from one source (`source_id`), so nothing doubles."""

import asyncio
import json
import logging
import time
import uuid
from collections import deque
from collections.abc import Callable, Iterable, Mapping, Sequence
from contextlib import ExitStack
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from itertools import islice
from typing import Any

from pydantic import BaseModel
from sqlalchemy import Delete, Update, delete, func, or_, select, update
from sqlalchemy.dialects.postgresql import distinct_on, insert
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from spbe_edge.bus import Bus, Subscription, Topic
from spbe_edge.clock import Clock
from spbe_edge.config import LaneConfig, Settings
from spbe_edge.db import repo
from spbe_edge.db.models import (
    Attempt,
    DeviceHeartbeat,
    GateEvent,
    Lane,
    SiteEvent,
    SyncState,
    Vehicle,
)
from spbe_edge.ids import uuid7
from spbe_edge.passages import Around, Raise, judge, same_plate, used_up
from spbe_edge.passages import Vehicle as Seen
from spbe_edge.topics import (
    ALERT,
    ANPR,
    BARRIER_CMD,
    BARRIER_STATE,
    FACE,
    LOOP,
    RFID,
    STATE,
    Alert,
    AnprRead,
    BarrierCmd,
    BarrierState,
    FaceResult,
    LaneSnapshot,
    LoopState,
    RfidRead,
)
from spbe_edge.vision.anpr.plate_rules import normalize

TOPICS: tuple[Topic[Any], ...] = (
    RFID,
    LOOP,
    ANPR,
    FACE,
    BARRIER_CMD,
    BARRIER_STATE,
    STATE,
    ALERT,
)
FACES = {"MATCH", "NO_MATCH", "NOT_LIVE", "NO_FACE", "TIMEOUT", "NO_CANDIDATES"}
MOVES = {"PERANGKAT": "HAND", "EMERGENCY": "EMERGENCY"}  # who pressed -> why
REFUSALS = {"LOOP_OCCUPIED", "LOOP_UNREADABLE", "PORTAL_BUSY"}
LET_IN = ("IDLE", "OPENING", "PASSING")  # a lane with no pass, or one at its barrier step
ALIVE = "events_alive"  # sync_state: until when everything is recorded
STILL = "events_open"  # sync_state: per loop, since when a vehicle has no row yet; none: no key
# a vehicle the camera alone saw is no accusation yet (design section 7 item 7)
CAMERA_TRUSTED = False

ROUND_S = 1.0
SWITCH_EVERY = timedelta(seconds=10)
ALIVE_EVERY = timedelta(seconds=60)
JUMP = timedelta(seconds=5)  # the PC's clock went back by more than this: it was set
STALL = timedelta(seconds=45)  # nor does a round take this long: set forward (over DB_S)
DB_S = 30  # a database that hangs: the round is given up, the bus is drained meanwhile
MAX_KEPT = 5000  # events in memory while the database is away
BATCH = 500
JUDGED = 100  # vehicles a round
JUDGE_ROWS = 2000  # the rows it looks at, the newest
LOOKBACK = timedelta(minutes=10)  # a row can be committed after one with a later id
KEEP = timedelta(days=90)
PRUNE_EVERY = timedelta(days=1)
UNREAD = timedelta(days=1)  # a passing nobody looked up in the recording by then
TAG_GONE = timedelta(seconds=30)
FLICKER = timedelta(seconds=3)  # a loop clear for less is still the same vehicle
NEAR = timedelta(seconds=20)  # a tag or plate read this long before the loop is the vehicle's
JUDGE_AFTER = timedelta(seconds=10)
LINGERS = timedelta(seconds=60)  # a truck that passed is still in the antenna's view this long
CLOSE_ANSWER = timedelta(seconds=5)
RAISE_ANSWER = timedelta(seconds=18)  # devices/io.py tries a failed raise again for 10 s
HAND_ROW = timedelta(seconds=5)  # a hand press's row comes after its move
UNEXPLAINED = timedelta(seconds=10)
CARRIED = timedelta(minutes=10)
REVERSED = timedelta(seconds=2)  # the barrier went up again for the vehicle that came then
HORIZON = timedelta(days=1)  # how far back a judgement looks

Loop = tuple[str, int]  # IO module, loop input
log = logging.getLogger(__name__)


def around(
    rows: Iterable[SiteEvent],
    v: Seen,
    plates: Mapping[uuid.UUID, str] | None = None,
    *,
    emergency: bool = False,
    edge_gap: bool = False,
    marks: frozenset[str] = frozenset(),
) -> Around:
    """What the stored rows of the vehicle's portal say of the time around it: BARRIER, SYSTEM and
    the PASSAGE rows before it. `plates`: an attempt's truck; `marks`: more of the vehicle before.

    One vehicle uses up one pass. A PASS its vehicle did not use (another visit's, a vehicle whose
    plate differs, one that turned back) goes on to the next one, at most CARRIED old. A row with a
    visit has that visit's pass, whatever plate was read. A vehicle only the camera saw at the same
    time as the loop is this one, not the one before."""
    rows = sorted(rows, key=lambda r: r.at)
    raises = [_raise(r, plates or {}) for r in rows if r.code == "BARRIER" and _raises(r)]
    since: datetime | None = None
    prev_end: datetime | None = None
    left: list[Raise] = []
    names: set[str] = set()
    for p in rows:
        if p.code != "PASSAGE" or p.at >= v.start:
            continue
        prev = _seen(p)
        if "loop" in v.seen_by and prev.end >= v.start and p.source_id.startswith("pass:cam:"):
            continue
        names = {m for m in (prev.plate, prev.tag_plate) if m}
        prev_end = prev.end
        unsure = prev.seen_by == {"camera"} and not CAMERA_TRUSTED
        if unsure and not prev.plate and p.visit_id is None:
            continue  # maybe no vehicle at all: the truck behind it keeps its pass
        left = [r for r in left if p.at - r.at <= CARRIED]
        there = left + [r for r in raises if (since is None or r.at > since) and r.at <= prev.end]
        used = [r for r in there if p.visit_id is not None and r.visit_id == p.visit_id]
        if not used and p.data.get("process") == "YES":
            used = used_up(prev, there)
        names |= {r.plate for r in used if r.plate}
        left = [r for r in there if r.kind == "PASS" and r not in used]
        since = prev.end
    own = [r for r in raises if (since is None or r.at > since) and r.at <= v.end]
    return Around(
        prev_end=prev_end,
        raises=(*(r for r in left if v.start - r.at <= CARRIED), *own),
        emergency=emergency,
        arm_may_be_up=_arm_may_be_up(rows, v),
        edge_gap=edge_gap or any(_gap_near(r, v) for r in rows),
        camera_trusted=CAMERA_TRUSTED,
        prev_marks=marks | names,
        reversed_for_it=any(
            r.code == "BARRIER"
            and r.data.get("why") == "REVERSE"
            and abs(r.at - v.start) <= REVERSED
            for r in rows
        ),
    )


def _raises(r: SiteEvent) -> bool:
    return r.data.get("action") == "open" and r.data.get("why") != "REVERSE"


def _raise(r: SiteEvent, plates: Mapping[uuid.UUID, str]) -> Raise:
    why = r.data.get("why")
    return Raise(
        at=r.at,
        kind="PASS" if why in ("PASS", "OVERRIDE") else "HAND",
        confirmed=r.data.get("result") == "ok",
        plate=plates.get(r.attempt_id) if r.attempt_id else None,
        allowed=why == "OVERRIDE",
        visit_id=r.visit_id,
        lane=r.lane,
    )


def _seen(p: SiteEvent) -> Seen:
    d = p.data
    return Seen(
        p.at, p.until or p.at, frozenset(d.get("seen_by") or ()), d.get("plate"), d.get("tag_plate")
    )


def _arm_may_be_up(rows: Iterable[SiteEvent], v: Seen) -> bool:
    """The last lowering before it was refused, failed or skipped, or was turned around."""
    up = False
    for r in rows:
        if r.code != "BARRIER":
            continue
        if r.data.get("action") == "close" and r.at <= v.start:
            up = r.data.get("result") != "ok"
        elif r.data.get("why") == "REVERSE" and r.at <= v.end:
            up = True
    return up


def _gap_near(r: SiteEvent, v: Seen) -> bool:
    """Something of the vehicle may be missing; a lost event may be its raise, long before it."""
    if r.code != "SYSTEM" or r.until is None:
        return False
    before = {"EDGE_GAP": NEAR, "EVENTS_DROPPED": CARRIED}.get(r.data.get("what", ""))
    return before is not None and r.at <= v.end and r.until >= v.start - before


@dataclass
class _Tag:
    """A tag in view of the antennas, until not read for TAG_GONE."""

    source: str
    first: datetime
    last: datetime
    strength: int
    lanes: list[str]
    started: bool = False


@dataclass
class _OnLoop:
    start: datetime
    unsure: bool  # its start or end is only "since unknown"
    emergency: bool
    end: datetime | None = None  # None: still there
    grab: uuid.UUID | None = None  # its photo (event_photos.py)
    turned: bool = False  # its lane ended its pass before the barrier was told to open


@dataclass
class _LoopView:
    """One physical loop, whichever lanes read it."""

    on: set[str] = field(default_factory=set)  # the lanes that say occupied
    doubt: bool = True  # what it did since the start or the last outage is unknown
    now: _OnLoop | None = None


@dataclass(frozen=True)
class _Read:
    at: datetime
    lane: str
    what: str  # the EPC, or the plate
    strength: int = 0
    by: str = ""


@dataclass(frozen=True)
class _Gone:
    """A vehicle that left the loop, waiting for its judgement."""

    key: Loop
    source: str
    seen: _OnLoop
    end: datetime
    tags: tuple[_Read, ...]
    plates: tuple[_Read, ...]


@dataclass
class _Move:
    """What the bus said about a barrier, in its order."""

    at: datetime
    lane: str
    what: str  # cmd, or an answer: open, closed, fault, blocked
    action: str = ""  # a cmd's
    which: str | None = None  # a cmd's
    note: str = ""  # a blocked close's
    used: bool = False


@dataclass
class _Press:
    """A BARRIER row of a pass, waiting for its relay's answer."""

    row: SiteEvent
    cmd: _Move | None = None


class EventRecorder:
    def __init__(
        self,
        cfg: Settings,
        sessions: async_sessionmaker[AsyncSession],
        bus: Bus,
        clock: Clock,
        emergency: Callable[[str], bool],  # Palang Darurat holds the lane's portal up
        came: Callable[[Callable[[], bool]], uuid.UUID | None],  # a new vehicle at an idle gate
        passed: Callable[[SiteEvent, uuid.UUID | None], None],  # a stored PASSAGE, what `came` gave
    ) -> None:
        self.cfg, self.sessions, self.bus, self.clock = cfg, sessions, bus, clock
        self.emergency, self.came, self.passed = emergency, came, passed
        self._recorded = bool(cfg.recording.dir) and cfg.recording.mode == "terus"
        self._was_off = False
        self._pruned: datetime | None = None
        self._fresh()

    def _fresh(self) -> None:
        """Nothing known: the start of the edge, the switch turned off, or the PC's clock set."""
        self._kept: dict[str, SiteEvent] = {}  # to store, by source, oldest first
        self._epcs: dict[str, str] = {}  # a kept TAG's full EPC, for its plate; never stored
        self._dropped: tuple[datetime, datetime, int] | None = None
        self._tags: dict[str, _Tag] = {}
        self._loops: dict[Loop, _LoopView] = {}
        self._gone: deque[_Gone] = deque()
        self._judging = False  # a round's results are paired with the first of _gone
        self._reads: deque[_Read] = deque(maxlen=MAX_KEPT)
        self._plates: deque[_Read] = deque(maxlen=100)
        self._moves: deque[_Move] = deque(maxlen=300)
        self._presses: list[_Press] = []
        self._lane: dict[str, LaneSnapshot] = {}
        self._no_face: dict[str, uuid.UUID] = {}  # lane -> the attempt whose NO_CANDIDATES is kept
        self._down: dict[str, tuple[str, datetime]] = {}  # device -> its open DEVICE row
        self._copied: set[str] = set()  # sources already read, of the rows still looked at
        self._last_tag: dict[Loop, tuple[datetime, str]] = {}  # the vehicle before: gone at, EPC
        self._floor: datetime | None = None  # rows from here on are copied; None: not begun
        self._gaps: list[tuple[datetime, datetime]] = []  # nothing was recorded in these
        self._missed: deque[tuple[str, datetime]] = deque(maxlen=100)  # passes with no row
        self._stray: set[uuid.UUID] = set()  # rows stored while the clock was ahead
        self._at: datetime | None = None  # the last round
        self._was_at: datetime | None = None  # what the clock said before it was set
        self._alive_at: datetime | None = None
        self._told_still: dict[str, str] | None = None  # None: what an earlier run said may stand
        self._switch_at: datetime | None = None
        self._on = False  # what the switch last said
        self._failing = False

    # --- running -------------------------------------------------------------------------------

    async def run(self) -> None:
        started = True  # listen before the switch is known: a loop says its first reading once
        while True:
            try:
                if started or await self._switched_on():
                    await self._record()
                else:
                    await self._prune()
                started, self._was_off = False, True
            except Exception as e:  # the database away: the switch is asked again
                self._failed(e)
            await self.clock.sleep(SWITCH_EVERY.total_seconds())

    async def _switched_on(self) -> bool:
        async with asyncio.timeout(DB_S), self.sessions() as s:
            return await repo.event_log_on(s)

    async def _prune(self) -> None:
        now = self.clock.now()
        if self._pruned is None or abs(now - self._pruned) >= PRUNE_EVERY:
            async with asyncio.timeout(DB_S), self.sessions() as s, s.begin():
                await s.execute(_too_old())
                await s.execute(_unread())
            self._pruned = now

    async def _record(self) -> None:
        """Listen and store until the switch goes off."""
        with ExitStack() as subs:
            listening = [
                asyncio.create_task(
                    self._listen(lane.id, subs.enter_context(self.bus.subscribe(lane.id, topic)))
                )
                for lane in self.cfg.lanes
                for topic in TOPICS
            ]
            try:
                while await self._safe_round():
                    await self.clock.sleep(ROUND_S)
            finally:
                for task in listening:
                    task.cancel()
                await asyncio.gather(*listening, return_exceptions=True)
                self._fresh()  # no EPC stays in memory

    async def _listen(self, lane: str, events: Subscription[Any]) -> None:
        """Take each event at once, whatever the database does: the bus never piles up for us."""
        async for event in events:
            try:
                self._take(lane, event)
            except Exception as e:  # the type only: a message could carry an EPC
                log.warning("gate event %s not taken: %s", type(event).__name__, type(e).__name__)

    async def _safe_round(self) -> bool:
        try:
            on = await self._round()
        except Exception as e:  # all of it is still in memory: the next round tries again
            self._failed(e)
            return True
        self._failing = False
        return on

    def _failed(self, e: Exception) -> None:
        if not self._failing:  # once per outage, the type only: a message could carry an EPC
            log.warning("gate events not written: %s", type(e).__name__)
        self._failing = True

    # --- the bus -------------------------------------------------------------------------------

    def _take(self, lane: str, event: BaseModel) -> None:
        now = self.clock.now()
        match event:
            case RfidRead():
                self._tag(lane, event)
            case AnprRead():
                self._plate(lane, event)
            case FaceResult():
                if event.reason in FACES:
                    self._face(lane, event.ts, f"bus:{event.event_id}", event)
            case LoopState():
                self._loop(lane, event)
            case LaneSnapshot():
                self._state(lane, event, now)
            case BarrierCmd() if event.action != "stop":
                self._move(_Move(now, lane, "cmd", event.action, event.which))
            case BarrierState():
                self._move(_Move(event.ts, lane, event.state))
            case Alert(code="BARRIER_CLOSE_BLOCKED"):
                self._move(_Move(event.ts, lane, "blocked", note=event.message))
            case Alert(code="IO_UNREACHABLE") if (key := self._key(lane)) is not None:
                self._loops.setdefault(key, _LoopView()).doubt = True

    def _keep(self, row: SiteEvent, epc: str | None = None) -> None:
        if row.source_id not in self._kept:
            self._make_room()
        self._kept[row.source_id] = row
        if epc is not None:
            self._epcs[row.source_id] = epc

    def _make_room(self) -> None:
        """The oldest goes, counted: the newest are the ones still to be judged."""
        if len(self._kept) + len(self._tags) + len(self._gone) < MAX_KEPT:
            return
        if self._kept:
            self._drop(next(iter(self._kept)))
        elif self._gone and not self._judging:
            gone = self._gone.popleft()
            self._lost(gone.seen.start, gone.end)

    def _drop(self, source: str) -> None:
        self._epcs.pop(source, None)
        if (row := self._kept.pop(source, None)) is not None:
            self._lost(row.at)

    def _lost(self, at: datetime, until: datetime | None = None) -> None:
        first, last, n = self._dropped or (at, at, 0)
        self._dropped = min(first, at), max(last, until or at), n + 1

    def _move(self, move: _Move) -> None:
        if len(self._moves) == self._moves.maxlen:
            self._lost(self._moves[0].at)
        self._moves.append(move)

    def _tag(self, lane: str, e: RfidRead) -> None:
        self._reads.append(_Read(e.ts, lane, e.epc, e.strength))
        tag = self._tags.get(e.epc)
        if tag is not None and e.ts - tag.last > TAG_GONE:
            self._tag_gone(e.epc, tag)
            tag = None
        if tag is None:
            self._make_room()
            tag = self._tags[e.epc] = _Tag(f"bus:{e.event_id}", e.ts, e.ts, e.strength, [lane])
        tag.last, tag.strength = max(tag.last, e.ts), max(tag.strength, e.strength)
        if lane not in tag.lanes:
            tag.lanes.append(lane)

    def _tag_gone(self, epc: str, tag: _Tag) -> None:
        del self._tags[epc]
        data = {
            "tag": epc[-4:],
            "plate": None,
            "strength": max(0, min(100, tag.strength)),
            "lanes": tag.lanes,
            "started_pass": tag.started,
        }
        self._keep(_row("TAG", tag.source, tag.first, data, until=tag.last, lane=tag.lanes[0]), epc)

    def _plate(self, lane: str, e: AnprRead) -> None:
        if (plate := normalize(e.plate)) is None:
            return
        claude = e.raw_text.startswith("claude:")  # vision/anpr/service.py
        by = "claude" if claude else "camera"
        self._plates.append(_Read(e.ts, lane, plate.display, by=by))
        data = {"plate": plate.display, "by": "claude" if claude else "local"}
        attempt = e.attempt_id or self._attempt(lane)
        self._keep(_row("PLATE", f"bus:{e.event_id}", e.ts, data, lane=lane, attempt_id=attempt))

    def _face(self, lane: str, at: datetime, source: str, e: FaceResult | None) -> None:
        reason = e.reason if e else "NO_CANDIDATES"
        data = {"result": "NO_MATCH" if e and e.outsider else reason}  # the truck is held
        attempt = e.attempt_id if e else self._attempt(lane)
        self._keep(_row("FACE", source, at, data, lane=lane, attempt_id=attempt))

    def _attempt(self, lane: str) -> uuid.UUID | None:
        return snap.attempt_id if (snap := self._lane.get(lane)) else None

    def _state(self, lane: str, snap: LaneSnapshot, now: datetime) -> None:
        before, self._lane[lane] = self._lane.get(lane), snap
        ended = snap.state == "IDLE" or before is None or snap.attempt_id != before.attempt_id
        if before is not None and before.state not in LET_IN and ended:
            view = self._loops.get(key) if (key := self._key(lane)) else None
            if view and view.now and view.now.end is None:
                view.now.turned = True  # reset under it: it may back out
        if snap.attempt_id is None:
            return
        if snap.rfid_epc is not None and (tag := self._tags.get(snap.rfid_epc)) is not None:
            tag.started = True
        nobody = snap.face is not None and snap.face.reason == "NO_CANDIDATES"  # not on the bus
        if nobody and self._no_face.get(lane) != snap.attempt_id:
            self._no_face[lane] = snap.attempt_id
            self._face(lane, now, f"bus:{snap.attempt_id}", None)

    # --- the loop ------------------------------------------------------------------------------

    def _key(self, lane_id: str) -> Loop | None:
        io = next((ln.io for ln in self.cfg.lanes if ln.id == lane_id), None)
        return (io.module, io.loop_input) if io else None

    def _lanes_on(self, key: Loop) -> list[LaneConfig]:
        return [ln for ln in self.cfg.lanes if (ln.io.module, ln.io.loop_input) == key]

    def _portal(self, key: Loop) -> set[str]:
        """The lanes on the loop, and those that move the same barriers."""
        arms = {(ln.io.module, tuple(ln.io.barrier_coils)) for ln in self._lanes_on(key)}
        same = {
            ln.id for ln in self.cfg.lanes if (ln.io.module, tuple(ln.io.barrier_coils)) in arms
        }
        return same | {ln.id for ln in self._lanes_on(key)}

    def _loop(self, lane: str, e: LoopState) -> None:
        """Occupied while any of its lanes says so. The first change after the start or an outage
        ends the doubt, and what it starts or ends is unsure."""
        if (key := self._key(lane)) is None:
            return
        view = self._loops.setdefault(key, _LoopView())
        was = bool(view.on)
        if e.state == "occupied":
            view.on.add(lane)
        else:
            view.on.discard(lane)
            snap = self._lane.get(lane)
            if view.now and snap and snap.state not in LET_IN:
                view.now.turned = True  # as the lane was before it heard of this clear
        if was == bool(view.on):
            # switched on mid-run, a first "clear" may be a truck leaving: the doubt stays
            view.doubt = view.doubt and (was or self._was_off)
            return
        there = view.now
        if view.on:
            if there is not None and there.end is not None and e.ts - there.end < FLICKER:
                there.end = None
                there.unsure = there.unsure or view.doubt
            else:
                self._leaves(key, view)
                view.now = _OnLoop(e.ts, view.doubt, self.emergency(lane))
                if not view.doubt and self._idle(key):
                    view.now.grab = self._photo(key)
        elif there is not None:
            there.end, there.unsure = e.ts, there.unsure or view.doubt
            there.emergency = there.emergency or self.emergency(lane)
        view.doubt = False

    def _idle(self, key: Loop) -> bool:
        """Recording, and every lane of the portal is known to have no pass."""
        lanes = [self._lane.get(ln) for ln in self._portal(key)]
        return self._on and all(snap is not None and snap.state == "IDLE" for snap in lanes)

    def _photo(self, key: Loop) -> uuid.UUID | None:
        try:
            return self.came(lambda: self._idle(key))
        except Exception as e:  # a photo is never worth the events
            log.warning("a vehicle's photo not started: %s", type(e).__name__)
            return None

    def _leaves(self, key: Loop, view: _LoopView) -> None:
        """The vehicle is gone for good: its LOOP row, and its judgement a little later."""
        there, view.now = view.now, None
        if there is None or there.end is None:
            return
        lanes = [ln.id for ln in self._lanes_on(key)]
        source = f"{_loop_name(key)}{there.start.isoformat()}"
        lane = lanes[0] if len(lanes) == 1 else None
        data = {"lanes": lanes, "unsure": there.unsure}
        self._keep(_row("LOOP", source, there.start, data, until=there.end, lane=lane))
        self._make_room()
        portal, first = self._portal(key), there.start - NEAR

        def near(reads: Iterable[_Read], end: datetime = there.end) -> tuple[_Read, ...]:
            return tuple(r for r in reads if r.lane in portal and first <= r.at <= end)

        tags, plates = near(self._reads), near(self._plates)
        self._gone.append(_Gone(key, source, there, there.end, tags, plates))

    # --- a round: one short transaction --------------------------------------------------------

    async def _round(self) -> bool:
        """Store what there is; False once the switch is off."""
        now, on = self.clock.now(), True
        if self._at is not None and not -JUMP <= now - self._at <= STALL:
            self._clock_set(self._at, now)
        self._at, self._judging = now, False
        for epc, tag in list(self._tags.items()):
            if now - tag.last > TAG_GONE:
                self._tag_gone(epc, tag)
        for key, view in self._loops.items():
            if view.now and view.now.end and now - view.now.end >= FLICKER:
                self._leaves(key, view)
        asked = self._switch_at is None or now - self._switch_at >= SWITCH_EVERY
        async with asyncio.timeout(DB_S), self.sessions() as s, s.begin():
            if asked:
                self._on = on = await repo.event_log_on(s)
                if not on and self._switch_at is None:
                    return False  # never on: what was heard meanwhile is not kept
            if on:
                await self._copy(s, now)
            dropped = self._dropped
            batch = list(self._kept.items())[:BATCH]
            whole = len(batch) == len(self._kept)
            await _store(s, _dropped_row(dropped))
            refused = await self._save(s, batch)
            judged: list[SiteEvent | None] = []
            last_tag = dict(self._last_tag)
            if on and whole and not refused:  # a lost row is told first: it may be a raise
                self._judging = True
                judged = await self._judge(s, now, last_tag)
            alive = whole and (
                not on or self._alive_at is None or now - self._alive_at >= ALIVE_EVERY
            )
            if alive:
                await _alive(s, now)
            still = self._still(len(judged)) if on else {}
            # said whenever ALIVE moves on, taken back at once
            tells = still != self._told_still and (alive or not still)
            if tells:
                await _open(s, still)
            pruned = self._pruned is None or abs(now - self._pruned) >= PRUNE_EVERY
            if pruned:
                await s.execute(_unread())
        if pruned:
            self._pruned = now
        if asked and on:
            self._switch_at = now
        if alive:
            self._alive_at = now
        if tells:
            self._told_still = still
        for source in refused:
            self._drop(source)
        self._stored(batch, dropped)
        self._last_tag = last_tag
        for row in judged:
            gone = self._gone.popleft()
            if row is None:
                self._lost(gone.seen.start, gone.end)
            else:
                self._tell(row, gone.seen.grab)
        self._judging = False
        return on or not whole or self._dropped is not None  # off: all of it is written first

    def _still(self, judged: int) -> dict[str, str]:
        """Per loop, since when a vehicle is on it or waits for its row; the first ones have it."""
        out: dict[str, str] = {}
        waiting = [(g.key, g.seen) for g in islice(self._gone, judged, None)]
        there = [(key, view.now) for key, view in self._loops.items() if view.now]
        for key, seen in (*waiting, *there):  # oldest first
            out.setdefault(_loop_name(key), seen.start.isoformat())
        return out

    def _clock_set(self, was: datetime, now: datetime) -> None:
        """The PC's clock was set: begun again as after a restart, but the lanes and the loops tell
        only what changes, so what they said last still stands."""
        loops, lanes = self._loops, self._lane
        self._fresh()
        self._was_at, self._lane = was, lanes
        for key, view in loops.items():
            held = any(self.emergency(lane) for lane in view.on)
            there = _OnLoop(now, True, held) if view.on else None
            self._loops[key] = _LoopView(view.on, now=there)

    async def _save(self, s: AsyncSession, batch: list[tuple[str, SiteEvent]]) -> list[str]:
        """Store the batch; one by one if the database refuses it. The sources it refused."""
        if not batch:
            return []
        try:
            async with s.begin_nested():
                await _store(s, [await self._ready(s, source, row) for source, row in batch])
            return []
        except DBAPIError as e:
            if not _refused(e):
                raise
        if len(batch) == 1:
            return [batch[0][0]]
        return [source for one in batch for source in await self._save(s, [one])]

    def _stored(
        self, batch: list[tuple[str, SiteEvent]], dropped: tuple[datetime, datetime, int] | None
    ) -> None:
        for source, row in batch:
            if self._kept.get(source) is row:  # not written anew meanwhile
                del self._kept[source]
                self._epcs.pop(source, None)
        if dropped is not None and self._dropped is not None:
            first, last, n = self._dropped
            self._dropped = (first, last, n - dropped[2]) if n > dropped[2] else None

    def _tell(self, row: SiteEvent, grab: uuid.UUID | None) -> None:
        try:
            self.passed(row, grab)
        except Exception as e:  # a photo is never worth the events
            log.warning("a passing's photo not started: %s", type(e).__name__)

    async def _ready(self, s: AsyncSession, source: str, row: SiteEvent) -> SiteEvent:
        if (epc := self._epcs.get(source)) is not None:
            row.data = {**row.data, "plate": await _plate_of(s, epc)}
        return row

    # --- the rows the gate wrote itself --------------------------------------------------------

    async def _begin(
        self, s: AsyncSession, now: datetime
    ) -> tuple[datetime, list[DeviceHeartbeat]]:
        """Where the last recording stopped, and the devices that are down already."""
        value = await s.scalar(select(SyncState.value).where(SyncState.key == ALIVE))
        alive = datetime.fromisoformat(value) if value else None
        hb = DeviceHeartbeat
        last = select(hb).ext(distinct_on(hb.device_id)).order_by(hb.device_id, hb.ts.desc())
        down = [r for r in await s.scalars(last) if r.status == "DOWN"]
        q = select(SiteEvent).where(SiteEvent.code == "DEVICE", SiteEvent.until.is_(None))
        for r in await s.scalars(q):
            self._down[r.data["device"]] = r.source_id, r.at
        floor = now if alive is None else min(alive, now) - LOOKBACK
        stored = select(SiteEvent.source_id).where(SiteEvent.id >= _id_at(now - floor))
        self._copied |= set(await s.scalars(stored))
        self._copied |= {source for source, _ in self._down.values()}
        if alive is None:
            return floor, down
        off = self._was_off and self._was_at is None  # else the edge started, or its clock was set
        source, data = f"{'off' if off else 'edge'}:{alive.isoformat()}", {"what": "EDGE_GAP"}
        gap = _row("SYSTEM", source, min(alive, now), data | {"count": 1}, until=now)
        self._keep(gap)
        q = select(SiteEvent).where(SiteEvent.code == "SYSTEM", SiteEvent.id >= _id_at(now - floor))
        q = q.where(SiteEvent.data["what"].astext == "EDGE_GAP", SiteEvent.until >= floor)
        self._gaps = [_unrecorded(r) for r in (gap, *await s.scalars(q))]
        if self._was_at is None and alive > now + JUMP:
            self._was_at = alive
        if self._was_at is not None and self._was_at > now:
            later = SiteEvent.id >= _id_at(timedelta(0)), SiteEvent.at > now + JUMP
            self._stray = set(await s.scalars(select(SiteEvent.id).where(*later)))
        return floor, down

    async def _copy(self, s: AsyncSession, now: datetime) -> None:
        begins = self._floor is None
        floor, down = (self._floor, []) if self._floor else await self._begin(s, now)
        ids, looked_at = _id_at(now - floor), set[str]()
        hb = DeviceHeartbeat
        beats = {r.id: r for r in await s.scalars(select(hb).where(hb.id >= ids))}
        for beat in sorted((beats | {r.id: r for r in down}).values(), key=lambda r: r.ts):
            self._device(beat)
            looked_at.add(f"beat:{beat.id}")
        ge, to, code = GateEvent, GateEvent.payload["to"], GateEvent.payload["code"]
        q = (
            select(ge, Lane.code)
            .join(Lane, Lane.id == ge.lane_id)
            .where(ge.id >= ids, ge.ts >= floor)
            .where(or_(ge.type == "BARRIER", to.astext == "HOLD", code.astext == "TAILGATE"))
            .order_by(ge.ts, ge.id)
        )
        for event, lane in await s.execute(q):
            if not (begins and self._other_time(event, lane, now)):
                self._gate_row(event, lane)
            looked_at.add(f"gate:{event.id}")
        self._answers(now)
        self._floor = max(floor, now - LOOKBACK)
        self._copied = looked_at

    def _device(self, beat: DeviceHeartbeat) -> None:
        if f"beat:{beat.id}" in self._copied:
            return
        device, source = beat.device_id, f"device:{beat.id}"
        if beat.status == "DOWN":
            if source not in self._copied:
                self._down[device] = source, beat.ts
                self._keep(_row("DEVICE", source, beat.ts, {"device": device}))
        elif device in self._down and beat.ts > self._down[device][1]:
            source, at = self._down.pop(device)
            if any(a < at and beat.ts < b for a, b in self._gaps):
                self._kept.pop(source, None)  # all of it while nothing was recorded
                return
            self._keep(_row("DEVICE", source, at, {"device": device}, until=beat.ts))

    def _other_time(self, e: GateEvent, lane: str, now: datetime) -> bool:
        """Written before the clock was set. A pass may still wait for its truck; a row dated ahead
        is not taken: it would be some later vehicle's."""
        if self._was_at is None:
            return False
        if _is_pass(e) and self._was_at - CARRIED <= e.ts <= self._was_at + ALIVE_EVERY:
            self._missed.append((lane, now))
        return self._was_at > now and e.ts > now + JUMP

    def _gate_row(self, e: GateEvent, lane: str) -> None:
        source, p = f"gate:{e.id}", e.payload
        if source in self._copied:
            return
        if any(a < e.ts < b for a, b in self._gaps):  # written while the switch was off
            if _is_pass(e):
                self._missed.append((lane, e.ts))
            return
        base = _row("", source, e.ts, {}, lane=lane, attempt_id=e.attempt_id, visit_id=e.visit_id)
        if e.type == "STATE_CHANGE":
            base.code, base.data = "HOLD", {"hold": p.get("reason")}
        elif e.type == "ALERT":
            base.code, base.data = "TAILGATE", {"plate": _clean(p.get("plate"))}
        else:
            self._barrier(base, p)
            return
        self._keep(base)

    def _barrier(self, row: SiteEvent, p: Mapping[str, Any]) -> None:
        """A press (Perangkat, Palang Darurat, a reversal) has its result in its row; a pass's row
        is only the wish, written before the relay moves."""
        action, result = p.get("action"), p.get("result")
        if action not in ("open", "close"):
            return  # end_hold moves nothing
        by_pass = "OVERRIDE" if p.get("basis") == "OVERRIDE" else "PASS"
        why = "REVERSE" if p.get("basis") == "REVERSE" else MOVES.get(p.get("source", ""), by_pass)
        row.code = "BARRIER"
        row.data = {
            "action": action,
            "which": p.get("which"),
            "why": why,
            "result": "unconfirmed",
            "refusal": None,
        }
        if result is None:
            self._presses.append(_Press(row))
            return
        if result == "done":
            self._answer(row, "ok")
            if action == "open":  # its answer explains no other raise
                said = [m for m in self._moves if m.what == "open" and m.lane == row.lane]
                before = [m for m in said if not m.used and m.at <= row.at]
                if before:
                    before[-1].used = True
        elif result in REFUSALS:
            self._answer(row, "refused", result)
        else:
            self._answer(row, "unconfirmed")

    def _answer(self, row: SiteEvent, result: str, refusal: str | None = None) -> None:
        row.data = {**row.data, "result": result, "refusal": refusal}
        self._keep(row)

    def _answers(self, now: datetime) -> None:
        """The passes' moves whose relay has answered, or had its time."""
        self._presses = [p for p in self._presses if not self._answered(p, now)]
        for m in self._moves:
            if m.what != "open" or m.used or now - m.at < UNEXPLAINED:
                continue
            m.used = True
            if any(
                c.what == "cmd" and c.lane == m.lane and m.at - RAISE_ANSWER <= c.at <= m.at
                for c in self._moves
            ):
                continue  # a pass's late answer
            # a hand press whose row was lost: the barrier went up all the same
            data = {"action": "open", "which": None, "why": "HAND", "result": "ok", "refusal": None}
            self._keep(_row("BARRIER", f"bus:{uuid7()}", m.at, data, lane=m.lane))
        while self._moves and now - self._moves[0].at > 2 * LINGERS:
            self._moves.popleft()

    def _answered(self, p: _Press, now: datetime) -> bool:
        row, action = p.row, p.row.data["action"]
        moves = [m for m in self._moves if m.lane == row.lane]
        if p.cmd is None:
            mine = (m for m in moves if m.what == "cmd" and m.action == action and not m.used)
            p.cmd = next((m for m in mine if m.at >= row.at), None)
            if p.cmd is None:  # the edge restarted between the two
                if now - row.at < CLOSE_ANSWER:
                    return False
                self._answer(row, "unconfirmed")
                return True
            p.cmd.used = True
            row.data = {**row.data, "which": p.cmd.which}
        cmd = p.cmd
        # by identity: the moves keep the bus's order, and equal ones exist
        after = moves[next((i for i, m in enumerate(moves) if m is cmd), -1) + 1 :]
        if action == "close":
            return self._lowered(row, cmd, after, now)
        opened = next((m for m in after if m.what == "open" and not m.used), None)
        if opened is not None and opened.at - cmd.at <= RAISE_ANSWER:
            failed = any(m.what == "fault" for m in after[: after.index(opened)])
            if failed and now - opened.at < HAND_ROW:
                return False  # it may be the answer to a hand press, whose row is on its way
            opened.used = True
            self._answer(row, "ok")
            return True
        if now - cmd.at < RAISE_ANSWER:
            return False
        self._answer(row, "unconfirmed")
        return True

    def _lowered(self, row: SiteEvent, cmd: _Move, after: list[_Move], now: datetime) -> bool:
        said = [m for m in after if m.what in ("closed", "fault", "blocked")]
        first = next((m for m in said if m.at - cmd.at <= CLOSE_ANSWER), None)
        if first is None and now - cmd.at < CLOSE_ANSWER:
            return False
        if first is not None and first.what == "blocked":
            unreadable = "cannot be read" in first.note
            busy = "PORTAL_BUSY" if "still uses it" in first.note else "LOOP_OCCUPIED"
            self._answer(row, "refused", "LOOP_UNREADABLE" if unreadable else busy)
        else:  # nothing said: Palang Darurat skipped it
            ok = first is not None and first.what == "closed"
            self._answer(row, "ok" if ok else "unconfirmed")
        return True

    # --- the judgement -------------------------------------------------------------------------

    async def _judge(
        self, s: AsyncSession, now: datetime, last_tag: dict[Loop, tuple[datetime, str]]
    ) -> list[SiteEvent | None]:
        """The vehicles gone for JUDGE_AFTER, oldest first, once all before them is stored. None,
        and nothing after it: the database refused this one, so it is told as lost first."""
        ready: list[_Gone] = []
        for g in islice(self._gone, JUDGED):
            waits = any(p.row.at <= g.end for p in self._presses)
            if now - g.end < JUDGE_AFTER or waits:
                break
            ready.append(g)
        if not ready:
            return []
        since = _id_at(now - ready[0].seen.start + HORIZON)
        codes = ("BARRIER", "SYSTEM", "PASSAGE")
        q = select(SiteEvent).where(SiteEvent.code.in_(codes), SiteEvent.id >= since)
        q = q.where(SiteEvent.at <= max(g.end for g in ready) + REVERSED)
        read = list(await s.scalars(q.order_by(SiteEvent.id.desc()).limit(JUDGE_ROWS)))
        # not all of it: a pass older than what was read may be missing
        known = read[-1].at + LINGERS if len(read) == JUDGE_ROWS else None
        rows = [r for r in read if r.id not in self._stray]
        plates = await trucks(s, rows)
        out: list[SiteEvent | None] = []
        for g in ready:
            try:
                gap = g.seen.unsure or (known is not None and g.seen.start - CARRIED < known)
                async with s.begin_nested():
                    row = await self._passage(s, g, rows, plates, last_tag, gap)
                    await _store(s, [row])
            except DBAPIError as e:
                if not _refused(e):
                    raise
                return [*out, None]
            rows.append(row)
            out.append(row)
        return out

    async def _passage(
        self,
        s: AsyncSession,
        g: _Gone,
        rows: Sequence[SiteEvent],
        plates: Mapping[uuid.UUID, str],
        last_tag: dict[Loop, tuple[datetime, str]],
        gap: bool,
    ) -> SiteEvent:
        portal, prefix = self._portal(g.key), f"pass:{_loop_name(g.key)}"
        here = [
            r
            for r in rows
            if r.code == "SYSTEM"
            or (r.code == "BARRIER" and r.lane in portal)
            or (r.code == "PASSAGE" and _same_gate(r, prefix, portal))
        ]
        v = Seen(g.seen.start, g.end, frozenset({"loop"}))
        gone, tag_before = last_tag.get(g.key, (None, ""))
        marks = frozenset({tag_before} - {""})
        a = around(here, v, plates, emergency=g.seen.emergency, edge_gap=gap, marks=marks)
        # the truck before it is still in the antenna's view: its marks are not this one's
        old = a.prev_marks if a.prev_end and v.start - a.prev_end < LINGERS else frozenset[str]()
        epc, tag_plate = await _best_tag(s, g, old)
        read = next(
            (r for r in reversed(g.plates) if not any(same_plate(r.what, m) for m in old)), None
        )
        seen_by = ["loop", *(["camera"] if read else []), *(["tag"] if epc else [])]
        let_in = a.emergency or any(
            r.confirmed and v.start - NEAR <= r.at <= v.end for r in a.raises
        )
        v = replace(
            v,
            seen_by=frozenset(seen_by),
            plate=read.what if read else None,
            tag_plate=tag_plate,
            tag_id=epc,
            turned_back=g.seen.turned and not let_in,
        )
        verdict = judge(v, a)
        missed = any(ln in portal and v.start - CARRIED <= t <= v.end for ln, t in self._missed)
        if missed and verdict.process == "NO":  # the pass that has no row may be its own
            verdict = judge(v, replace(a, edge_gap=True))
        last_tag.pop(g.key, None)
        if epc is not None:
            last_tag[g.key] = g.end, epc
        lanes = self._lanes_on(g.key)
        way = [ln.id for ln in lanes if len(lanes) == 1 or ln.direction == verdict.direction]
        data = {
            "direction": verdict.direction,
            "seen_by": seen_by,
            "process": verdict.process,
            "opened_by": verdict.opened_by,
            "reason": verdict.reason,
            "allowed": verdict.allowed,
            "plate": v.plate,
            "plate_by": read.by if read else None,
            "tag_plate": v.tag_plate,
            "photo_note": "WAITING" if self._recorded else None,  # event_evidence.py closes it
        }
        if self._recorded and verdict.process == "NO" and seen_by == ["loop"]:
            data["checking"] = True  # perhaps only a person: event_evidence.py looks
        return _row(
            "PASSAGE",
            f"pass:{g.source}",
            v.start,
            data,
            until=v.end,
            lane=way[0] if len(way) == 1 else None,
            visit_id=verdict.visit_id,
        )


def _is_pass(e: GateEvent) -> bool:
    """A raise for a truck, as `_barrier` tells it."""
    p = e.payload
    hand = p.get("source") in MOVES or p.get("basis") == "REVERSE"
    return e.type == "BARRIER" and p.get("action") == "open" and not hand


def _unrecorded(gap: SiteEvent) -> tuple[datetime, datetime]:
    """Of a stored EDGE_GAP. The edge may have run on for ALIVE_EVERY after it last said so; the
    switch says when it goes off."""
    ran_on = timedelta(0) if gap.source_id.startswith("off:") else ALIVE_EVERY
    return gap.at + ran_on, gap.until or gap.at


def _same_gate(r: SiteEvent, prefix: str, portal: set[str]) -> bool:
    if r.source_id.startswith("pass:loop:"):
        return r.source_id.startswith(prefix)
    return r.lane is None or r.lane in portal


def _loop_name(key: Loop) -> str:
    return f"loop:{key[0]}/{key[1]}:"


def _row(
    code: str,
    source: str,
    at: datetime,
    data: dict[str, Any],
    *,
    until: datetime | None = None,
    lane: str | None = None,
    attempt_id: uuid.UUID | None = None,
    visit_id: uuid.UUID | None = None,
) -> SiteEvent:
    return SiteEvent(
        id=uuid7(),
        code=code,
        at=at,
        until=until,
        lane=lane,
        attempt_id=attempt_id,
        visit_id=visit_id,
        source_id=source,
        data=data,
        revision=1,
    )


def _dropped_row(dropped: tuple[datetime, datetime, int] | None) -> list[SiteEvent]:
    if dropped is None:
        return []
    first, last, count = dropped
    data = {"what": "EVENTS_DROPPED", "count": count}
    return [_row("SYSTEM", f"dropped:{uuid7()}", first, data, until=last)]


def _refused(e: DBAPIError) -> bool:
    """The database will not take the data itself (SQLSTATE class 22 or 23), now or later."""
    return str(getattr(e.orig, "sqlstate", None))[:2] in ("22", "23")


def _id_at(ago: timedelta) -> uuid.UUID:
    """The first uuid7 of that long ago (and a minute): the only index on a row's time."""
    ms = max(0, int((time.time() - ago.total_seconds()) * 1000) - 60_000)
    return uuid.UUID(int=ms << 80)


def _clean(plate: str | None) -> str | None:
    """A plate as the contract takes it."""
    found = normalize(plate) if plate else None
    return found.display if found else None


async def _plate_of(s: AsyncSession, epc: str) -> str | None:
    vehicle = await repo.vehicle_by_epc(s, epc, blocked=True)
    return _clean(vehicle.plate_display) if vehicle else None


async def _best_tag(
    s: AsyncSession, g: _Gone, old: frozenset[str]
) -> tuple[str | None, str | None]:
    """The strongest tag read on the loop, else shortly before it, with its truck's plate."""
    best: dict[str, tuple[bool, int]] = {}
    for r in g.tags:
        best[r.what] = max(best.get(r.what, (False, 0)), (r.at >= g.seen.start, r.strength))
    for epc in sorted(best, key=lambda e: best[e], reverse=True):
        plate = await _plate_of(s, epc)
        if epc not in old and not (plate and any(same_plate(plate, m) for m in old)):
            return epc, plate
    return None, None


async def _store(s: AsyncSession, rows: list[SiteEvent]) -> None:
    """New rows, and new content of stored ones: a higher revision, to be sent again."""
    if not rows:
        return
    names = ("id", "code", "at", "until", "lane", "attempt_id", "visit_id", "source_id", "data")
    q = insert(SiteEvent).values([{n: getattr(r, n) for n in names} for r in rows])
    new, old = q.excluded, SiteEvent
    content = {n: new[n] for n in ("until", "lane", "visit_id", "data")}
    changed = or_(*(getattr(old, n).is_distinct_from(value) for n, value in content.items()))
    again = {"revision": old.revision + 1, "sent_at": None, "result": None}
    await s.execute(
        q.on_conflict_do_update(index_elements=["source_id"], set_=content | again, where=changed)
    )


async def _open(s: AsyncSession, still: dict[str, str]) -> None:
    if still:
        await s.merge(SyncState(key=STILL, value=json.dumps(still)))
    else:
        await s.execute(delete(SyncState).where(SyncState.key == STILL))


async def _alive(s: AsyncSession, now: datetime) -> None:
    q = insert(SyncState).values(key=ALIVE, value=now.isoformat())
    new = {"value": q.excluded.value, "updated_at": func.now()}
    await s.execute(q.on_conflict_do_update(index_elements=["key"], set_=new))
    await s.execute(_too_old())


async def trucks(s: AsyncSession, rows: Iterable[SiteEvent]) -> dict[uuid.UUID, str]:
    """The plate of each row's attempt's truck."""
    attempts = {r.attempt_id for r in rows if r.attempt_id is not None}
    q = select(Attempt.id, Vehicle.plate_display).join(Vehicle, Vehicle.id == Attempt.vehicle_id)
    return {attempt: plate for attempt, plate in await s.execute(q.where(Attempt.id.in_(attempts)))}


def _too_old() -> Delete:
    return delete(SiteEvent).where(SiteEvent.id < _id_at(KEEP))


def _unread() -> Update:
    """The evidence worker is off or gone: its rows do not wait for good."""
    note = SiteEvent.data["photo_note"]
    q = update(SiteEvent).where(SiteEvent.code == "PASSAGE", note.astext == "WAITING")
    closed = SiteEvent.data.concat({"photo_note": "NO_RECORDING"})
    again = {"revision": SiteEvent.revision + 1, "sent_at": None, "result": None}
    return q.where(SiteEvent.id < _id_at(UNREAD)).values(data=closed, **again)

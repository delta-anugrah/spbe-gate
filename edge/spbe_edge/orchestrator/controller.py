"""The gate lane at work (SPEC-EDGE §4): a LaneController per lane runs its state machine
(lane_in.py, lane_out.py) on what the devices and services publish on the bus and what the tablet
sends, and carries out its effects: the DB lookups, the face request, the visit (opened at IN,
closed at OUT with its Good Received / Good Issue), the barrier. One event is one DB transaction
holding its rows and its logbook steps (gate_events); the DB triggers of the nine contract
tables write their outbox rows in that same transaction (migration 0003); the bus hears what
came of it once committed: the lane's snapshot, alerts, the face request, the barrier command."""

import asyncio
import copy
import logging
import math
import time
import uuid
from collections import deque
from collections.abc import Awaitable, Callable
from dataclasses import replace
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any, Literal, TypeVar, cast
from zoneinfo import ZoneInfo

from pydantic import BaseModel
from sqlalchemy import exists, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from spbe_edge.bus import Bus, Subscription, Topic
from spbe_edge.clock import Clock
from spbe_edge.config import LaneConfig, Settings
from spbe_edge.db import repo
from spbe_edge.db.models import (
    Attempt,
    Checklist,
    Crew,
    Document,
    GateEvent,
    Nonconformity,
    Override,
    QcSampling,
    Transaction,
    UnloadingParam,
    User,
    Vehicle,
    Visit,
)
from spbe_edge.devices.base import Speaker
from spbe_edge.orchestrator import checklist, lane_out
from spbe_edge.orchestrator.lane_in import (
    FACILITY_WAIT,
    SPELL,
    TAG_CHOICE,
    CheckFace,
    CloseVisit,
    CrewRef,
    DocRef,
    Effect,
    EndAttempt,
    LaneIn,
    LoadDocuments,
    LoadVisit,
    OpenGate,
    Rules,
    Say,
    State,
    Transition,
    VehicleRef,
    VisitRef,
    VisitSop,
    doc_amount,
)
from spbe_edge.topics import (
    ALERT,
    ANPR,
    ANPR_PENDING,
    ANPR_TRY,
    BARRIER_CMD,
    BARRIER_STATE,
    FACE,
    FACE_REQUEST,
    LOOP,
    RFID,
    STATE,
    Alert,
    AnprPending,
    AnprRead,
    AnprTry,
    AudioOutput,
    BarrierCmd,
    Barriers,
    BarrierState,
    FaceRequest,
    FaceResult,
    LaneCrew,
    LaneDocument,
    LaneFace,
    LaneInside,
    LaneSnapshot,
    LaneStep,
    LaneTagChoice,
    LaneTagRest,
    LaneTypedDocument,
    LaneVehicle,
    LaneVoice,
    LoopState,
)
from spbe_edge.vision.anpr.plate_rules import Plate, lookalike_keys, normalize

TICK_S = 0.5  # how soon a timeout comes due
SWITCHES_EVERY = timedelta(seconds=5)  # an idle lane rereads Setelan Gate's switches this often
TAG_REST = timedelta(seconds=60)  # a tag that just passed the gate starts nothing there again yet
INSIDE_SHOWN = timedelta(seconds=30)  # how long the tablet shows a tag of a vehicle still inside
TAG_GONE = timedelta(minutes=5)  # a pass whose truck's tag is out of view this long is over
# shortcut: one loop cannot count trucks; another tag this strong this long is a guess, tune both
TAILGATE_STRENGTH, TAILGATE_AFTER = 80, timedelta(seconds=20)
TAILGATE_SHOWN = timedelta(minutes=2)
# shortcut: a fixed wait for the truck when the loop says nothing; tune it on the site's photos
PHOTO_WAIT = timedelta(seconds=6)
TRY_FIELDS = {"n", "ts", "by", "plate", "text", "kept"}
OUT_FIRST = timedelta(seconds=30)  # lane OUT read the tag this long before lane IN took it
DROP_LOG_EVERY = timedelta(seconds=30)  # a tag not counted is logged once per reason this often
SCAN_WINDOW = timedelta(seconds=15)  # a MANUAL lane's "Mulai scan": the next tag starts the pass
Mode = Literal["AUTO", "MANUAL"]
CANCELLED_AT_GATE = "CANCELLED_AT_GATE"  # a visit flag: the gate keeper closed it at lane IN
REFRESH_EVERY = timedelta(seconds=2)  # a lane waiting on the visit or the facility looks again
DECIDERS = frozenset({"GATE_KEEPER", "DEVELOPER"})  # the two roles since migration 0022
VOICE_KEPT = 40  # the snapshot's last voice clips (a spelled plate alone is up to 11)
VOICE_EPOCH = uuid.uuid4().hex  # this edge process: the tablet sees a restart when it changes
# the failure clips an explicit retry by the gate keeper may say again (successes stay once)
RETRY_IDENTITY = frozenset({"rfid_tidak_valid", "plat_tidak_terbaca", "plat_tidak_terdaftar"})
RETRY_DOC = frozenset({"dokumen_tidak_valid"})
RETRY_FACE = frozenset({"wajah_tidak_terdaftar", "wajah_tidak_cocok"})
# a clip's first word: the Setelan Gate switch that lets it play
VOICE_SWITCH = {
    "rfid": "voice_rfid",
    "plat": "voice_plate",
    "dokumen": "voice_doc",
    "wajah": "voice_face",
    "gerbang": "voice_gate",
    "apd": "voice_apd",
    "fasilitas": "voice_facility",
    SPELL: "voice_plate_spell",  # migration 0021; no row: off
}
log = logging.getLogger(__name__)
Event = Callable[[LaneIn, datetime], list[Effect]]
Check = Callable[[LaneIn], None]
Save = Callable[[AsyncSession], Awaitable[None]]
M = TypeVar("M", bound=BaseModel)


UNDER = (State.OPENING, State.PASSING)  # the barrier was told to open: a truck may be under it


class Refused(Exception):
    """A tablet action the lane cannot take now; the API answers it with `status`."""

    def __init__(self, status: int, reason: str) -> None:
        super().__init__(reason)
        self.status, self.reason = status, reason


class LaneController:
    def __init__(
        self,
        lane: LaneConfig,
        cfg: Settings,
        sessions: async_sessionmaker[AsyncSession],
        bus: Bus,
        clock: Clock,
        speaker: Speaker | None = None,
    ) -> None:
        t = cfg.timeouts
        rules = Rules(
            cfg.site.enforcement,
            lane.face_required,
            t.identify_s,
            t.checklist_s,
            t.face_s,
            tag_settle_s=t.tag_settle_s,
        )
        self.machine = lane_out.LaneOut(rules) if lane.direction == "OUT" else LaneIn(rules)
        self.lane, self.cfg, self.sessions, self.bus, self.clock = lane, cfg, sessions, bus, clock
        self.attempt_id: uuid.UUID | None = None
        self.barrier = "closed"  # as last commanded, or as the IO driver reports it
        self._lock = asyncio.Lock()
        self._ids: tuple[uuid.UUID, uuid.UUID] | None = None  # site, lane rows
        self._attempt_vehicle: uuid.UUID | None = None
        self._outgoing: list[tuple[Topic[Any], BaseModel]] = []  # for the bus once committed
        self._shown: LaneSnapshot | None = None
        self._claude_for: uuid.UUID | None = None  # the pass whose plate Claude is reading
        self._read_plate: tuple[str, bool] | None = None  # the ANPR's last plate, by Claude or not
        self._camera_read: tuple[str, bool] | None = None  # likewise, this pass's, for its record
        self._tries: list[AnprTry] = []  # this pass's plate reads, for its record
        self._stuck_told = False
        self._handling = 0  # bus events and ticks in hand
        self._switches_at: datetime | None = None  # when Setelan Gate's switches were last read
        self._typed: dict[str, str | None] | None = None  # the number being checked, and by whom
        self._inside: tuple[LaneInside, datetime] | None = None  # and when its tag was last read
        self._idle_reads: dict[uuid.UUID, datetime] = {}  # trucks read with the whole gate idle
        self._out_first: uuid.UUID | None = None  # lane IN: the truck, if lane OUT read it first
        self._busy_at: datetime | None = None  # last tag dropped as the portal's other lane is busy
        self._unknown_tag: tuple[str, datetime] | None = None  # the last unregistered tag, idle
        # (tag or vehicle id, plate, when read, tag): the last tag dropped as its truck just passed
        self._rest_read: tuple[str, str | None, datetime, str] | None = None
        self._tag_at: datetime | None = None  # when a tag of this pass's truck was last read
        self._loop_at: datetime | None = None  # occupied since; None: clear, or no loop
        self._follower: str | None = None  # PASSING: another truck's plate, its tag read strongly
        self._tailgate: tuple[str, datetime] | None = None  # that truck, once told
        self._drop_logged: dict[tuple[str, str], datetime] = {}  # (reason, tag) -> logged at
        self.speaker = speaker
        self.audio_output: AudioOutput = "tablet"
        self.voice_speed = 85
        self.loop_sensor = False  # set by start_lanes when the lane's IO module reads a loop
        self.loop_lost: Callable[[], bool] = lambda: False  # it reads one but cannot now; LaneIo's
        self._short_for: uuid.UUID | None = None  # the pass whose loop was occupied too briefly
        # a gate with lowering relays: LaneIo's position and left_up; None: it closes by itself
        self.arms: Callable[[], str | None] = lambda: None
        self.left_up: Callable[[], bool] = lambda: False
        self._closing: uuid.UUID | None = None  # the pass whose lowering was not answered yet
        self._lost_pass = False  # PASSING: its loop was lost at some point of this pass
        self.held: Callable[[], bool] = lambda: False  # the update hold; start_lanes wires it
        self.portal: list[LaneController] = []  # the other lanes through this gate (link_lanes)
        self.loop_shared = False  # they stand on this lane's loop too: it starts no pass here
        self._passed: dict[str, datetime] = {}  # tag or vehicle id -> when it passed this lane
        # Setelan Gate's voice switches; none read yet: on, but the plate spelling (no row: off)
        self._voice_on: dict[str, bool] = {"voice_plate_spell": False}
        self._voice: deque[LaneVoice] = deque(maxlen=VOICE_KEPT)
        self._seq = 0
        self._voicing: list[tuple[uuid.UUID | None, str]] = []  # this event's clips, until commit
        self._said: tuple[uuid.UUID | None, set[str]] = (None, set())  # the attempt's clips
        self._refreshed_at: datetime | None = None  # last look at a waiting visit or facility
        self._visit_id: uuid.UUID | None = None  # the visit this pass opened or closed
        # the gate CCTV photo (foto_gate.py), started once committed; start_lanes wires it
        self.photo: Callable[[uuid.UUID, str], None] = lambda _visit, _jenis: None
        self._photos: list[tuple[uuid.UUID, str]] = []  # this event's, until commit
        self.mode: Mode = "AUTO"  # the Gate page's switch (lane_modes), read by load_mode
        self._mode_loaded = False
        self._scan_until: datetime | None = None  # MANUAL: the open "Mulai scan" window's end
        # gate-out's, waiting for its truck to reach the barrier, and when to take it anyway
        self._photo_due: tuple[uuid.UUID, str, datetime] | None = None

    @property
    def current_visit(self) -> uuid.UUID | None:
        """The visit of the pass in hand, for a barrier moved by hand; None between passes."""
        return self._visit_id if self.attempt_id is not None else None

    @property
    def busy(self) -> bool:
        """Something in hand: what a run on a fake clock waits for, the DB being real I/O."""
        return self._handling > 0 or self._lock.locked()

    # --- what the tablet and the bus tell the lane ---------------------------------------------

    def _no_new_pass(self, m: LaneIn) -> None:
        """During an update hold an idle lane takes no new vehicle; one mid-visit goes on."""
        if m.state is State.IDLE and self.held():
            raise Refused(503, "MAINTENANCE")

    async def arrive(self) -> None:
        """A vehicle on the loop."""
        await self.act(lambda m, now: m.arrive(now), self._no_new_pass)

    async def leave(self) -> None:
        """The loop is clear again: the vehicle passed, or backed out. A pass this lane opened
        lowers its barriers; one never opened is left alone, as IN and OUT may share them. With
        the loop unreadable LaneIo refuses to lower: nothing may then say or log it closed.
        With lowering relays the voice says it once they answered."""
        lost = self.loop_lost()
        silent = lost or self.arms() is not None

        def event(m: LaneIn, now: datetime) -> list[Effect]:
            if m.state is State.PASSING:  # LaneIo still refuses it onto an occupied loop
                self._send(BARRIER_CMD, BarrierCmd(action="close", reason="LEFT"))
                self._closing = self.attempt_id
                self._rest(m, now)
            return [e for e in m.leave(now) if not (silent and e == Say("gerbang_tertutup"))]

        async def save(s: AsyncSession) -> None:
            if self.machine.state is State.PASSING and not lost:
                _, lane_id = await self._db_ids(s)
                s.add(self._barrier_step(lane_id, self._visit_id, self.clock.now(), "close"))

        await self.act(event, save=save)

    async def reset(self) -> None:
        """The gate keeper ends a pass started by mistake (a tag or the loop by accident): the lane
        goes back to IDLE as on a loop clear, the reason RESET in the logbook."""

        def event(m: LaneIn, now: datetime) -> list[Effect]:
            if m.state is State.PASSING:
                self._send(BARRIER_CMD, BarrierCmd(action="stop", reason="RESET"))
                self._rest(m, now)
            silent = self.arms() is not None  # nothing lowers them: the tablet offers Turun
            out = m.leave(now, "RESET")
            return [e for e in out if not (silent and e == Say("gerbang_tertutup"))]

        await self.act(event)

    async def clear_for_update(self) -> None:
        """The cloud's "Update sekarang" ends the pass in hand (UPDATE in the logbook); the truck
        starts again after it. Never once the barrier was told to open: that truck may be
        under it, so its pass ends as usual."""
        await self.act(lambda m, now: [] if m.state in UNDER else m.leave(now, "UPDATE"))

    async def rfid(self, epc: str, strength: int = 100) -> None:
        """A tag the readers counted for this lane. At a gate IN and OUT share (one portal) the
        lane takes it only when the tag's data says this direction (an open visit: OUT), while no
        other lane of the portal has a truck in hand, and not within TAG_REST of the tag passing
        through it: the truck that just went in is still in view of the OUT antenna. A tag of no
        registered vehicle starts nothing: the tablet only shows it was read. A MANUAL
        lane takes one only in its "Mulai scan" window."""
        await self._note_idle_read(epc)
        if await self._waits_for_scan():
            self._dropped("manual", epc, "tag %s on a manual lane, no scan: not counted", epc)
            return
        if self.machine.state is State.IDLE and (
            busy := [o.lane.id for o in self.portal if o.machine.state is not State.IDLE]
        ):
            self._dropped("busy", epc, "tag %s while %s has a truck, not counted", epc, busy)
            async with self._lock:
                self._busy_at = self.clock.now()
                self._show()
            return
        async with self.sessions() as s:
            found = await repo.vehicle_by_epc(s, epc, blocked=True)
            vehicle = await self._ref(s, found)
            visit = await repo.open_visit(s, found.id) if found is not None else None
        self._note_tag(found, strength)
        if found is None and self.machine.state is State.IDLE:
            self._dropped("unknown", epc, "tag %s is not registered, not counted", epc)
            async with self._lock:
                self._unknown_tag = epc, self.clock.now()
                self._show()
            return
        wrong_side = found is not None and (visit is not None) == (self.lane.direction == "IN")
        if wrong_side and self.machine.state is State.IDLE:
            # IN and OUT antennas sit side by side: the other lane's truck starts no pass here
            self._dropped("side", epc, "tag %s on the wrong side, not counted", epc)
            if found is not None and visit is not None:  # lane IN: say so, it may be a stale visit
                seen = LaneInside(
                    visit_id=visit.id, plate=found.plate_display, gate_in_at=visit.gate_in_at
                )
                async with self._lock:
                    self._inside = seen, self.clock.now()
                    self._show()
            return
        if self._resting(epc, found.id if found is not None else None):
            self._dropped("rest", epc, "tag %s passed the gate a moment ago, not counted", epc)
            async with self._lock:
                key = str(found.id) if found is not None else epc
                plate = found.plate_display if found is not None else None
                self._rest_read = key, plate, self.clock.now(), epc
                self._show()
            return
        here = not wrong_side
        await self.act(lambda m, now: m.rfid(now, epc, vehicle, strength, here), self._no_new_pass)

    async def skip_rest(self, plate: str | None) -> None:
        """The gate keeper vouches that the truck whose tag rests is at this gate again: its rest
        ends and the tag counts as read now. Nothing when the lane no longer shows that truck."""
        async with self._lock:
            shown = self._shown_rest()
            if shown is None or self._rest_read is None or shown.plate != plate:
                return
            key, _, _, epc = self._rest_read
            for lane in (self, *self.portal):
                lane._passed.pop(key, None)
            self._rest_read = None
            self._show()
        log.info("lane %s: the rest of tag %s skipped at the tablet", self.lane.id, epc)
        await self.rfid(epc)

    async def _note_idle_read(self, epc: str) -> None:
        """Which antenna saw the truck first, by any of its tags (it has one on each side): a hint
        of its direction when no visit tells it."""
        if any(o.machine.state is not State.IDLE for o in (self, *self.portal)):
            return
        async with self.sessions() as s:
            truck = await repo.vehicle_by_epc(s, epc, blocked=True)
        now = self.clock.now()
        self._idle_reads = {k: t for k, t in self._idle_reads.items() if now - t <= OUT_FIRST}
        if truck is not None:
            self._idle_reads[truck.id] = now
        if self.lane.direction == "IN":
            outs = [o for o in self.portal if o.lane.direction == "OUT"]
            at = [o._idle_reads.get(truck.id) for o in outs] if truck is not None else []
            first = any(t and now - t <= OUT_FIRST for t in at)
            self._out_first = truck.id if truck is not None and first else None

    def _to_exit(self) -> Literal["possible", "likely"] | None:
        m = self.machine
        if (
            self.lane.direction != "IN"
            or m.vehicle is None
            or m.state in (State.IDLE, State.OPENING, State.PASSING)
            or not any(o.lane.direction == "OUT" for o in self.portal)
        ):
            return None
        return "likely" if self._out_first == m.vehicle.id else "possible"

    async def to_exit(self, staff_id: uuid.UUID) -> "LaneController":
        """Lane IN took a truck that is leaving (no open visit: it came in unrecorded). The gate
        keeper moves it to lane OUT, which holds it at NO_OPEN_VISIT to allow with a reason; one
        whose visit is open after all leaves by lane OUT's usual checks. Both lanes or neither:
        OUT starts inside IN's transaction, and ends again if that is not committed."""
        started = False
        out = next((o for o in self.portal if o.lane.direction == "OUT"), None)

        def check(m: LaneIn) -> None:
            if out is None or self._to_exit() is None:
                raise Refused(409, "NOT_LEAVING")

        def start(m: LaneIn, now: datetime) -> list[Effect]:
            own, v = self.machine, self.machine.vehicle
            effects = m.arrive(now)
            m.typed_by = own.typed_by
            if own.rfid_epc and own.rfid_vehicle and v and own.rfid_vehicle.id == v.id:
                return effects + m.rfid(now, own.rfid_epc, v)
            typed = own.plate_typed
            return effects + (m.plate(now, v.plate, v, read=not typed) if v else [])

        def free(m: LaneIn) -> None:
            _in(State.IDLE, "LANE_BUSY")(m)
            self._no_new_pass(m)

        async def save(s: AsyncSession) -> None:
            nonlocal started
            assert out is not None and self.machine.vehicle is not None
            user = await s.get(User, staff_id)
            _, lane_id = await self._db_ids(s)
            await out.act(start, free)
            started = True
            step = GateEvent(
                attempt_id=self.attempt_id,
                lane_id=lane_id,
                type="OVERRIDE",
                payload={
                    "action": "to_exit",
                    "plate": self.machine.vehicle.plate,
                    "out_first": self._to_exit() == "likely",
                    "user": str(staff_id),
                    "by": user.label if user else str(staff_id),
                },
                ts=self.clock.now(),
            )
            s.add(step)

        try:
            await self.act(lambda m, now: m.leave(now, "WRONG_WAY"), check, save)
        except Exception:
            if out is not None and started:
                await out.reset()  # lane IN still has the truck
            raise
        assert out is not None
        return out

    def _note_tag(self, found: Vehicle | None, strength: int) -> None:
        """A registered tag in view: this pass's truck is still here, or another one is close."""
        m = self.machine
        if found is None or m.state is State.IDLE:
            return
        if found.id == m.vehicle.id if m.vehicle is not None else found.id in m.tags:
            self._tag_at = self.clock.now()
        elif m.state is State.PASSING and strength >= TAILGATE_STRENGTH:
            self._follower = found.plate_display

    async def pick(self, vehicle_id: uuid.UUID, staff_id: uuid.UUID) -> None:
        """HOLD TAG_CHOICE: the gate keeper says which of the trucks read stands at the gate. Who
        picked, and among which tags, is a logbook step of its own."""
        async with self.sessions() as s:
            user = await s.get(User, staff_id)
        by = user.label if user else str(staff_id)  # never empty: that would read as automatic

        def check(m: LaneIn) -> None:
            if m.state is not State.HOLD or m.hold != TAG_CHOICE:
                raise Refused(409, "NOT_CHOOSING")
            if vehicle_id not in {t.vehicle.id for t in m.candidates()}:
                raise Refused(409, "NOT_A_CHOICE")

        async def save(s: AsyncSession) -> None:
            _, lane_id = await self._db_ids(s)
            read = self.machine.candidates()
            step = GateEvent(
                attempt_id=self.attempt_id,
                lane_id=lane_id,
                type="OVERRIDE",
                payload={
                    "action": "pick_vehicle",
                    "plate": next(t.vehicle.plate for t in read if t.vehicle.id == vehicle_id),
                    "vehicle": str(vehicle_id),
                    "read": [
                        {"plate": t.vehicle.plate, "epc": t.epc, "strength": t.strength}
                        for t in read
                    ],
                    "user": str(staff_id),
                    "by": by,
                },
                ts=self.clock.now(),
            )
            s.add(step)

        await self.act(lambda m, now: m.pick(now, vehicle_id, by), check, save)

    async def plate(
        self,
        plate: Plate,
        *,
        arriving: bool = False,
        typed: bool = False,
        reread: bool = False,
        staff_id: uuid.UUID | None = None,
    ) -> None:
        """A plate the ANPR read or the gate keeper typed. `arriving` (a truck photo): it brings
        the vehicle to an idle lane, and is refused once the lane is past identifying. `reread`:
        "Baca plat lagi", refused where the lane takes no plate. `typed`, `arriving` or `reread`
        is the gate keeper's own retry: a failed identity may be said again."""
        if typed:
            self._read_plate = None
        async with self.sessions() as s:
            vehicle = await self._ref(
                s, await repo.vehicle_by_plate_key(s, plate.key, blocked=True)
            )
            user = await s.get(User, staff_id) if staff_id and (typed or arriving) else None

        def check(m: LaneIn) -> None:
            if arriving:
                self._no_new_pass(m)
            if arriving and m.state is not State.IDLE and not m._identifying():
                raise Refused(409, "NOT_IDENTIFYING")
            if reread and not m.rereads_plate():
                raise Refused(409, "NOT_REREADING")

        def event(m: LaneIn, now: datetime) -> list[Effect]:
            out = m.arrive(now) if arriving else []  # first: arriving resets the lane
            tagged = self._tagged_lookalike(m, plate) if vehicle is None and not typed else None
            text = tagged.plate if tagged is not None else plate.display
            out += m.plate(now, text, vehicle or tagged, read=not typed)  # typed: never spelled
            if reread:
                self._camera_read = plate.display, False
            if user is not None and m.plate_text == text:
                m.typed_by = user.label  # a manual identity, by this gate keeper
            return out

        retry = typed or arriving or reread
        await self.act(event, check, again=RETRY_IDENTITY if retry else frozenset())

    def _tagged_lookalike(self, m: LaneIn, plate: Plate) -> VehicleRef | None:
        """The one truck whose own tag this pass read and whose plate the camera can have misread
        as `plate`. Never by the plate alone: that would let an unregistered truck in."""
        keys = lookalike_keys(plate)
        found = [t.vehicle for t in m.tags.values() if t.vehicle.plate.replace(" ", "") in keys]
        if len(found) != 1:
            return None
        log.info("lane %s: plate read %s taken for %s", self.lane.id, plate.display, found[0].plate)
        if self._read_plate is not None:
            self._read_plate = (found[0].plate, self._read_plate[1])
        return found[0]

    async def plate_missed(self) -> None:
        """ "Baca plat lagi" read nothing: said again, the lane unchanged."""

        def check(m: LaneIn) -> None:
            if not m.rereads_plate():
                raise Refused(409, "NOT_REREADING")

        await self.act(lambda m, now: [Say("plat_tidak_terbaca")], check, again=RETRY_IDENTITY)

    async def face(self, r: FaceResult) -> None:
        """The face service's answer, for the pass it was asked for."""
        crew = await self._crew(r.crew_id) if r.crew_id else None

        def event(m: LaneIn, now: datetime) -> list[Effect]:
            if self.attempt_id != r.attempt_id:
                return []
            return m.face(now, r.reason, crew, r.score, r.live_score, r.outsider, r.hint)

        await self.act(event)

    async def document(self, type_: str, number: str, staff_id: uuid.UUID | None = None) -> None:
        """The SPA / LO number the gate keeper typed (again, after a DOC_* hold): found, and
        judged against the vehicle; blank: on without a document, nothing said. Who typed it
        goes in the logbook step it causes."""
        found: list[DocRef | None] = []
        by: list[str | None] = []
        blank = not number.strip()  # "Lanjut tanpa dokumen" (Abel 2026-12-22)

        def check(m: LaneIn) -> None:
            if not m.needs_document():
                raise Refused(409, "DOC_CHECK_OFF")
            if not m.awaiting_number():
                raise Refused(409, "NOT_AT_DOC_CHECK")

        async def save(s: AsyncSession) -> None:
            row = None if blank else await repo.document_by_number(s, type_, number, lock=True)
            found.append(_doc(row) if row else None)
            user = await s.get(User, staff_id) if staff_id else None  # unknown: stays empty
            by.append(user.label if user else None)
            self._typed = {
                "type": type_,
                "number": "" if blank else number,
                "staff_id": str(staff_id) if staff_id else None,
                "user_code": user.code if user else None,
                "document_id": str(row.id) if row else None,
            }

        def event(m: LaneIn, now: datetime) -> list[Effect]:
            return m.no_document(now, by[0]) if blank else m.number(now, found[0], (type_, number))

        try:
            await self.act(event, check, save, again=frozenset() if blank else RETRY_DOC)
        finally:
            self._typed = None

    async def checklist(
        self, *, apd_ok: bool, seal_ok: bool | None, qty_ok: bool | None, notes: str | None
    ) -> None:
        """The gate keeper's checklist; opening the barrier despite failed checks needs a note."""

        def check(m: LaneIn) -> None:
            _in(State.CHECKLIST, "NOT_AT_CHECKLIST")(m)
            opens = m.checklist_opens(apd_ok=apd_ok, seal_ok=seal_ok, qty_ok=qty_ok)
            if opens and m.failed_checks() and not (notes or "").strip():
                raise Refused(422, "NOTES_REQUIRED")

        async def save(s: AsyncSession) -> None:
            row = Checklist(
                attempt_id=self.attempt_id,
                apd_ok=apd_ok,
                seal_ok=seal_ok,
                qty_ok=qty_ok,
                notes=notes,
            )
            s.add(row)

        await self.act(
            lambda m, now: m.checklist(now, apd_ok=apd_ok, seal_ok=seal_ok, qty_ok=qty_ok),
            check,
            save,
        )

    async def apd(self) -> None:
        """The gate keeper ticked the APD box: "APD lengkap" at once; elsewhere nothing."""
        await self.act(lambda m, now: m.apd(now))

    async def override(self, action: str, reason: str, user_id: uuid.UUID | None = None) -> None:
        """The gate keeper's answer to a HOLD (SPEC-EDGE §4.1): allow or reject, with the reason."""

        def check(m: LaneIn) -> None:
            _in(State.HOLD, "NOT_IN_HOLD")(m)
            if action == "allow" and m.resume is None:
                raise Refused(409, "NOTHING_TO_ALLOW")  # an unknown vehicle

        async def save(s: AsyncSession) -> None:
            _, lane_id = await self._db_ids(s)
            code = self.machine.hold
            user = await s.get(User, user_id) if user_id else None  # an unknown id stays empty
            if self.machine.rules.manager_hold and not _decides(user):
                raise Refused(403, "MANAGER_ONLY")  # the gate keeper reports, never decides
            if user is not None and code is not None:
                self.machine.approvers[code] = user.label
            await self._decided(s, code, action, reason, user)
            row = Override(
                attempt_id=self.attempt_id,
                user_id=user.id if user else None,
                hold_code=code,
                action=action.upper(),
                reason=reason,
            )
            step = GateEvent(
                attempt_id=self.attempt_id,
                lane_id=lane_id,
                type="OVERRIDE",
                payload={"hold": code, "action": action, "reason": reason},
                ts=self.clock.now(),
            )
            s.add_all([row, step])

        await self.act(lambda m, now: m.override(now, action, reason), check, save)

    async def cancel_visit(
        self, visit_id: uuid.UUID, reason: str, user_id: uuid.UUID | None = None
    ) -> None:
        """Lane IN: the gate keeper closes the visit of the vehicle shown inside (it left without
        lane OUT, or a test pass), so its tag starts a pass again. Its document stays as it is:
        a status is never lowered (contract 4.8)."""

        async def save(s: AsyncSession) -> None:
            shown = self._shown_inside()  # read under the lane's lock, as the tablet confirmed it
            if shown is None or shown.visit_id != visit_id:  # another tag read since: not that one
                raise Refused(409, "NO_VEHICLE_INSIDE")
            visit = await s.get(Visit, visit_id, with_for_update=True)
            if visit is None or visit.state != "IN_SITE" or visit.deleted_at is not None:
                raise Refused(409, "VISIT_NOT_OPEN")
            _, lane_id = await self._db_ids(s)
            user = await s.get(User, user_id) if user_id else None  # an unknown id stays empty
            visit.state, visit.flags = "CANCELLED", [*visit.flags, CANCELLED_AT_GATE]
            step = GateEvent(
                attempt_id=visit.in_attempt_id,
                lane_id=lane_id,
                type="OVERRIDE",
                payload={
                    "action": "cancel_visit",
                    "visit": str(visit.id),
                    "reason": reason,
                    "user": str(user.id) if user else None,
                },
                ts=self.clock.now(),
            )
            s.add(step)
            self._inside = None
            for lane in (self, *self.portal):
                lane._passed.pop(str(visit.vehicle_id), None)  # in again at once, no TAG_REST

        await self.act(lambda m, now: [], _in(State.IDLE, "LANE_BUSY"), save)

    async def retry_face(self) -> None:
        def check(m: LaneIn) -> None:
            if not m.can_rescan_face():
                raise Refused(409, "NOT_A_FACE_HOLD")

        await self.act(lambda m, now: m.retry_face(now), check, again=RETRY_FACE)

    async def load_mode(self) -> None:
        """The lane's gate mode as the Gate page last saved it (lane_modes; none: AUTO)."""
        async with self.sessions() as s:
            mode = await repo.lane_mode(s, self.lane.id)
        async with self._lock:
            if not self._mode_loaded:  # a set_mode meanwhile is newer than this read
                self.mode, self._mode_loaded = cast(Mode, mode), True
            self._show()

    async def set_mode(self, mode: Mode, staff_id: uuid.UUID | None = None) -> None:
        """The Gate page's Otomatis / Manual switch, kept over a restart. A pass in hand goes on
        as it is: the mode decides only what starts the next one."""
        async with self._lock:
            async with self.sessions() as s, s.begin():
                await repo.save_lane_mode(s, self.lane.id, mode, staff_id)
            self.mode, self._mode_loaded, self._scan_until = mode, True, None
            self._show()
        log.info("lane %s: mode %s (staff %s)", self.lane.id, mode, staff_id)

    async def start_scan(self) -> None:
        """ "Mulai scan" on a MANUAL lane: for SCAN_WINDOW the next tag (or the loop) starts a
        pass as on AUTO; none by then: the window closes silently, the lane stays idle."""

        def check(m: LaneIn) -> None:
            if self.mode != "MANUAL":
                raise Refused(409, "NOT_MANUAL")
            _in(State.IDLE, "LANE_BUSY")(m)
            if any(o.machine.state is not State.IDLE for o in self.portal):
                raise Refused(409, "SCAN_PORTAL_BUSY")  # its tag would be dropped anyway (rfid)
            self._no_new_pass(m)

        if not self._mode_loaded:
            await self.load_mode()
        async with self._lock:
            check(self.machine)
            self._scan_until = self.clock.now() + SCAN_WINDOW
            self._show()

    async def cancel_scan(self) -> None:
        """The gate keeper closes the "Mulai scan" window before its tag came."""
        async with self._lock:
            self._scan_until = None
            self._show()

    def _scan_left(self) -> int | None:
        """The open window's whole seconds left (rounded up); None once closed or run out."""
        if self._scan_until is not None and self.machine.state is State.IDLE:
            left = (self._scan_until - self.clock.now()).total_seconds()
            if left > 0:
                return math.ceil(left)
        self._scan_until = None
        return None

    async def _waits_for_scan(self) -> bool:
        """A MANUAL lane, idle, with no "Mulai scan" window open: a tag or the loop starts nothing.
        The mode not read yet (a tag right after a restart): read it first, so a MANUAL lane never
        takes one as AUTO; unreadable: the error drops the event (fails closed)."""
        if not self._mode_loaded:
            await self.load_mode()
        return (
            self.mode == "MANUAL" and self.machine.state is State.IDLE and self._scan_left() is None
        )

    async def exit_qty(self, qty: float | None, staff_id: uuid.UUID | None = None) -> None:
        """Lane OUT: the agent truck's filled cylinders (against its LO), or the skid tank's kg
        received (None: the SPA's, OQ #14), for the Good Issue / Good Received."""

        def check(m: LaneIn) -> None:
            out = _exit(m)
            _in(State.EXIT_CHECK, "NOT_AT_EXIT_CHECK")(m)
            if m.flow == "DISPATCH" and qty is None:
                raise Refused(422, "QTY_REQUIRED")
            if m.rules.sop_exit and m.flow != "DISPATCH":
                raise Refused(409, "NOT_COUNTED")  # SOP: a skid tank leaves on its BAST
            if m.rules.sop_exit and "VERIFY" in out.sop_missing():
                raise Refused(409, "VERIFY_FIRST")  # the Kepala Regu verifies, then the count

        async def save(s: AsyncSession) -> None:
            m = _exit(self.machine)
            if not m.rules.sop_exit or m.visit is None or qty is None:
                return
            visit = await s.get(Visit, m.visit.id, with_for_update=True)
            if visit is not None:
                user = await s.get(User, staff_id) if staff_id else None
                visit.cylinders_out = int(qty)
                visit.counted_by_name = user.label if user else None
                visit.counted_at = self.clock.now()

        await self.act(lambda m, now: _exit(m).exit(now, qty), check, save)

    async def refresh(self) -> None:
        """Look again at what the lane waits for: the visit's SOP records (BAST, verification,
        GI) at lane OUT, the facility switch for a skid tank at lane IN."""
        m = self.machine
        if _facility_pending(m):
            async with self.sessions() as s:
                ready = await repo.facility_ready(s)
            await self.act(lambda m, now: m.facility(now, ready))
        elif isinstance(m, lane_out.LaneOut) and m.state is State.EXIT_CHECK and m.visit:
            visit_id = m.visit.id
            async with self.sessions() as s:
                row = await s.get(Visit, visit_id, populate_existing=True)
                ref = await visit_ref(s, row) if row is not None else None
            await self.act(lambda m, now: _exit(m).refresh(now, ref))

    async def recheck(self) -> None:
        """Lane OUT: look at the visit again (the readings or the QC were recorded meanwhile), or
        count again after QTY_MISMATCH."""

        def check(m: LaneIn) -> None:
            if m.state is not State.HOLD or m.hold not in lane_out.RECHECKS:
                raise Refused(409, "NOT_A_VISIT_HOLD")

        await self.act(lambda m, now: _exit(m).recheck(now), check)

    async def tick(self) -> None:
        """Timeouts that came due; BARRIER_STUCK once if the vehicle stays on the loop too long."""
        if not self._mode_loaded:  # the first tick after a start, or the DB was away
            await self.load_mode()
        if self._photo_due is not None and self.clock.now() >= self._photo_due[2]:
            self._take_due_photo()
        await self.act(lambda m, now: [])
        await self._idle_switches()
        now = self.clock.now()
        if self._refreshed_at is None or now - self._refreshed_at >= REFRESH_EVERY:
            self._refreshed_at = now
            await self.refresh()
        m = self.machine
        late = timedelta(seconds=self.cfg.timeouts.passing_s)
        if m.state is State.PASSING and m.since and now - m.since >= late and not self._stuck_told:
            self._stuck_told = True
            stuck = "the vehicle has not cleared the loop"
            alert = Alert(ts=now, code="BARRIER_STUCK", message=stuck, severity="critical")
            self.bus.publish(self.lane.id, ALERT, alert)
        await self._watch_follower(now)
        if self._truck_gone(m, now):
            log.info("lane %s: the truck's tag is gone for %s, pass ended", self.lane.id, TAG_GONE)
            await self.act(
                lambda m, now: m.leave(now, "TAG_GONE") if self._truck_gone(m, now) else []
            )

    def _truck_gone(self, m: LaneIn, now: datetime) -> bool:
        """A pass begun by a tag, its truck out of the antenna's view, nothing under the barrier
        and no step taken for TAG_GONE: it drove off without the loop saying so. Never once the
        barrier was told to open. shortcut: a reader down that long looks the same; the truck's
        tag starts a new pass once it reads again."""
        if m.state in (State.IDLE, *UNDER) or not m.tags or m.since is None:
            return False
        if m.vehicle is not None and m.vehicle.id not in m.tags:
            return False  # known by its plate alone: no tag to miss, the gate keeper resets it
        last = max(m.since, self._tag_at or m.since)
        return self._loop_at is None and now - last >= TAG_GONE

    async def _watch_follower(self, now: datetime) -> None:
        """TAILGATE, once a pass: the loop stays occupied while another truck's tag reads
        strongly, so that truck may be going through behind this one."""
        m = self.machine
        if m.state is not State.PASSING:
            self._follower = None
            return
        if self._follower is None or self._loop_at is None or m.since is None:
            return
        told = self._tailgate is not None and self._tailgate[1] >= m.since
        if told or now - max(self._loop_at, m.since) < TAILGATE_AFTER:
            return
        plate = self._follower
        async with self.sessions() as s, s.begin():
            _, lane_id = await self._db_ids(s)
            step = GateEvent(
                attempt_id=self.attempt_id,
                visit_id=self._visit_id,
                lane_id=lane_id,
                type="ALERT",
                payload={"code": "TAILGATE", "plate": plate},
                ts=now,
            )
            s.add(step)
        message = f"{plate} may have followed the vehicle through"
        alert = Alert(ts=now, code="TAILGATE", message=message, severity="critical")
        self.bus.publish(self.lane.id, ALERT, alert)
        async with self._lock:
            self._tailgate = plate, now
            self._show()

    # --- the bus -------------------------------------------------------------------------------

    async def run(self) -> None:
        """Take what the devices and services publish for this lane, and let its timeouts come
        due, until cancelled."""
        lane = self.lane.id
        # the gate mode loads on the first tick, tag or loop (_waits_for_scan): subscribe first
        with (
            self.bus.subscribe(lane, RFID) as rfid,
            self.bus.subscribe(lane, LOOP) as loop,
            self.bus.subscribe(lane, ANPR) as anpr,
            self.bus.subscribe(lane, ANPR_PENDING) as anpr_pending,
            self.bus.subscribe(lane, ANPR_TRY) as anpr_tries,
            self.bus.subscribe(lane, FACE) as face,
            self.bus.subscribe(lane, BARRIER_STATE) as barrier,
        ):
            async with asyncio.TaskGroup() as tasks:
                tasks.create_task(self._each(rfid, lambda e: self.rfid(e.epc, e.strength)))
                tasks.create_task(self._each(loop, self._loop))
                tasks.create_task(self._each(anpr, self._anpr))
                tasks.create_task(self._each(anpr_pending, self._anpr_pending))
                tasks.create_task(self._each(anpr_tries, self._anpr_try))
                tasks.create_task(self._each(face, self.face))
                tasks.create_task(self._each(barrier, self._barrier))
                tasks.create_task(self._ticker())

    async def _each(self, events: Subscription[M], handle: Callable[[M], Awaitable[None]]) -> None:
        async for event in events:
            self._handling += 1
            try:
                await handle(event)
            except Refused:
                pass  # what the lane has no use for now, e.g. a plate for a lane past identifying
            except Exception:  # one bad event must not stop the lane
                log.exception("lane %s: %s failed", self.lane.id, type(event).__name__)
            finally:
                self._handling -= 1

    async def _ticker(self) -> None:
        while True:
            await self.clock.sleep(TICK_S)
            self._handling += 1
            try:
                await self.tick()
            except Exception:  # the DB away for a moment: the next tick tries again
                log.exception("lane %s: tick failed", self.lane.id)
            finally:
                self._handling -= 1

    def _take_due_photo(self) -> None:
        if self._photo_due is not None:
            visit, jenis, _ = self._photo_due
            self._photo_due = None
            self.photo(visit, jenis)

    async def _loop(self, e: LoopState) -> None:
        if e.state == "occupied":
            self._take_due_photo()  # the truck is under the barrier, in the CCTV's view
        if e.state == "clear":
            since, self._loop_at = self._loop_at, None
            if await self._passed_loop(since, e.ts):
                await self.leave()
            return
        self._loop_at = self._loop_at or e.ts
        # shared, the gate's loop: a tag, or the gate keeper, names the lane
        if not self.loop_shared and not await self._waits_for_scan():
            await self.arrive()

    async def _passed_loop(self, since: datetime | None, now: datetime) -> bool:
        """Whether the loop going clear ends the pass. With the barrier raised only a truck's time
        on it does (passing_min_s), on a shared loop counted from the raise: whoever stood under
        the arms before is not the truck. A shared loop ends no open pass before the raise:
        the truck waits in front of it; a rejected one only frees the lane."""
        m = self.machine
        if m.state is not State.PASSING:
            return not self.loop_shared or m.state is State.REJECTED
        if since is not None and self.loop_shared and m.since is not None:
            since = max(since, m.since)
        held = (now - since).total_seconds() if since is not None else 0.0
        if held >= self.cfg.timeouts.passing_min_s:
            return True
        log.warning("lane %s: loop occupied %.1f s, no truck: pass kept", self.lane.id, held)
        async with self._lock:
            self._short_for = self.attempt_id
            self._show()
        return False

    def _dropped(self, reason: str, epc: str, msg: str, *args: object) -> None:
        """A tag read not counted, at INFO once per tag and reason per DROP_LOG_EVERY: a truck
        parked in view of the antenna is read many times a second."""
        now, key = self.clock.now(), (reason, epc)
        if (at := self._drop_logged.get(key)) is not None and now - at < DROP_LOG_EVERY:
            return
        self._drop_logged = {k: t for k, t in self._drop_logged.items() if now - t < DROP_LOG_EVERY}
        self._drop_logged[key] = now
        log.info("lane %s: " + msg, self.lane.id, *args)

    def _rest(self, m: LaneIn, now: datetime) -> None:
        """The truck passed: its vehicle (any of its tags), or an unknown tag, rests on this
        portal for TAG_REST. A pass, not a display: the lane IN still shows it inside."""
        self._passed = {k: t for k, t in self._passed.items() if now - t < TAG_REST}
        if key := str(m.vehicle.id) if m.vehicle is not None else m.rfid_epc:
            self._passed[key] = now

    def _resting(self, epc: str, vehicle_id: uuid.UUID | None) -> bool:
        return self._rest_left(str(vehicle_id) if vehicle_id else epc) > timedelta(0)

    def _rest_left(self, key: str) -> timedelta:
        """How much of TAG_REST is left for a tag or vehicle id on this portal; 0 or less: none."""
        passed = [at for o in (self, *self.portal) if (at := o._passed.get(key)) is not None]
        return max(passed) + TAG_REST - self.clock.now() if passed else timedelta(0)

    async def _anpr(self, e: AnprRead) -> None:
        if e.attempt_id is not None and e.attempt_id != self.attempt_id:
            return  # read for a pass that has ended
        if (p := normalize(e.plate)) is not None:
            self._read_plate = (p.display, e.raw_text.startswith("claude:"))  # anpr/service.py
            self._camera_read = self._read_plate
            await self.plate(p)

    async def _anpr_try(self, e: AnprTry) -> None:
        if e.attempt_id == self.attempt_id:
            self._tries.append(e)

    async def _anpr_pending(self, e: AnprPending) -> None:
        async with self._lock:
            self._claude_for = e.attempt_id if e.pending else None
            self._show()

    async def _barrier(self, e: BarrierState) -> None:
        async with self._lock:
            self.barrier = e.state
            if e.state == "closed" and self._closing is not None and self.arms() is not None:
                self._speak(self._closing, "gerbang_tertutup")
                self._closing = None
            self._show()
        for lane in self.portal:  # the same arms; outside this lane's lock, as it may do the same
            async with lane._lock:
                lane._show()

    # --- one event, one transaction ------------------------------------------------------------

    async def act(
        self,
        event: Event,
        check: Check | None = None,
        save: Save | None = None,
        again: frozenset[str] = frozenset(),
    ) -> None:
        """Any timeout that came due, then `event`: `check` may refuse it, `save` records what the
        tablet sent in the same transaction as the event's effects. `again`: the failure clips
        this explicit retry may say again, once it is committed."""
        async with self._lock:
            await self._run(lambda m, now: m.tick(now))
            await self._run(event, check, save, again)
            self._show()

    async def _run(
        self,
        event: Event,
        check: Check | None = None,
        save: Save | None = None,
        again: frozenset[str] = frozenset(),
    ) -> None:
        kept = copy.deepcopy(self.machine), self.attempt_id, self._attempt_vehicle, self.barrier
        self._outgoing, self._voicing, self._photos = [], [], []
        try:
            async with self.sessions() as s, s.begin():
                if check is not None:
                    check(self.machine)
                if save is not None:
                    await save(s)
                await self._apply(s, event(self.machine, self.clock.now()))
        except BaseException:  # nothing was recorded: the lane is where it was
            self.machine, self.attempt_id, self._attempt_vehicle, self.barrier = kept
            raise
        for topic, payload in self._outgoing:
            self.bus.publish(self.lane.id, topic, payload)
        if self.machine.state is State.IDLE:  # it left without the loop saying so: better late
            self._take_due_photo()
        for visit, jenis in self._photos:  # after the barrier command: never in its way
            if jenis == "keluar" and self._loop_at is None:
                # a tag reads metres before the barrier: the photo was of an empty gate
                self._photo_due = visit, jenis, self.clock.now() + PHOTO_WAIT
            else:
                self.photo(visit, jenis)
        self._said[1].difference_update(again)
        for attempt, clip in self._voicing:
            self._speak(attempt, clip)

    def _speak(self, attempt: uuid.UUID | None, clip: str) -> None:
        """A committed clip, once per attempt, if its switch is on: into the snapshot for the
        tablet, and to the gate speaker. Only an explicit retry (`act`'s `again`) lets a failure
        clip be said again; a poll or a re-applied event never does."""
        first = clip.split("_", 1)[0]
        if not self._voice_on.get(VOICE_SWITCH[first], True):
            return
        if self._said[0] != attempt:
            self._said = (attempt, set())
        if clip in self._said[1]:
            return
        if first != SPELL:  # a plate's letters repeat ('B 1123'); the lane spells it once
            self._said[1].add(clip)
        # Unix ms: still increasing after an edge restart, which the tablet relies on
        self._seq = max(self._seq + 1, int(time.time() * 1000))
        self._voice.append(LaneVoice(seq=self._seq, clip=clip, attempt_id=attempt))
        if self.speaker is not None and self.audio_output != "tablet":
            self.speaker.say(clip)

    def _send(self, topic: Topic[M], payload: M) -> None:
        self._outgoing.append((topic, payload))

    async def _apply(self, s: AsyncSession, effects: list[Effect]) -> None:
        m = self.machine
        for e in effects:
            now = self.clock.now()
            match e:
                case Transition():
                    await self._log(s, e)
                case LoadDocuments():
                    await self._apply(s, m.documents(now))
                case CheckFace():
                    await self._apply(s, await self._ask_face(s, e.vehicle))
                case OpenGate() if held := m.recheck_document(now, await self._locked_doc(s, e)):
                    await self._apply(s, held)  # taken, cancelled or run out since it was typed
                case OpenGate():
                    await self._apply(s, m.opened(now, await self._open(s, e)))
                case LoadVisit():
                    await self._apply(s, _exit(m).visit_found(now, await self._visit(s, e)))
                case CloseVisit():
                    await self._apply(s, m.opened(now, await self._close(s, e)))
                case EndAttempt():
                    await self._end(s, e)
                case Say():
                    self._voicing.append((self.attempt_id, e.clip))

    async def _log(self, s: AsyncSession, t: Transition) -> None:
        _, lane_id = await self._db_ids(s)
        m, now = self.machine, self.clock.now()
        if t.before is State.IDLE:  # a vehicle at the gate: a new attempt
            attempt = Attempt(lane_id=lane_id, started_at=now)
            s.add(attempt)
            await s.flush()
            self.attempt_id, self._attempt_vehicle, self._stuck_told = attempt.id, None, False
            self._scan_until = None  # the window's tag came: the pass goes on as on AUTO
            self._tag_at = self._camera_read = None
            self._tries = []
            await self._take_switches(s)  # a change counts from the next vehicle
        if m.vehicle is not None and m.vehicle.id != self._attempt_vehicle:
            known = await s.get(Attempt, self.attempt_id)
            assert known is not None
            known.vehicle_id = self._attempt_vehicle = m.vehicle.id
        step = GateEvent(
            attempt_id=self.attempt_id,
            lane_id=lane_id,
            type="STATE_CHANGE",
            payload={"from": t.before, "to": t.after, "reason": t.reason, "flags": list(m.flags)},
            ts=now,
        )
        if self._typed is not None:  # the step a typed number caused, and only that one
            step.payload["typed"], self._typed = self._typed, None
        s.add(step)
        if t.after is State.HOLD and t.reason is not None:
            alert = Alert(ts=now, code=t.reason, message=f"held: {t.reason}", severity="warning")
            self._send(ALERT, alert)
            if t.reason not in (FACILITY_WAIT, TAG_CHOICE):  # a wait, not a failed check
                s.add(self._nonconformity(lane_id, t.reason))

    async def _take_switches(self, s: AsyncSession) -> None:
        """Setelan Gate's switches into the lane's rules."""
        on = await repo.gate_switches(s)
        m = self.machine
        m.rules = replace(
            m.rules,
            doc_check=on["doc_check"],
            cargo_check=on["cargo_check"],
            exit_check=on["exit_check"],
            kir_check=on["kir_check"],
            tag_check=on["tag_check"],
            exit_plate_check=on["exit_plate_check"],
            plate_from_rfid=on["plate_from_rfid"],
            manager_hold=on["manager_hold"],
            facility_check=on["facility_check"],
            crew_check=on["crew_check"],
            sop_exit=on["sop_exit"],
        )
        m.facility_ready = await repo.facility_ready(s)
        self._voice_on = {k: v for k, v in on.items() if k.startswith("voice_")}
        self.audio_output = cast(AudioOutput, await repo.audio_output(s))
        self.voice_speed = await repo.voice_speed(s)
        self._switches_at = self.clock.now()

    async def _idle_switches(self) -> None:
        """An empty lane shows the switches as they are now.

        Before its first vehicle it held the defaults (all on), so the tablet drew steps the
        Developer had switched off (Abel 2026-12-08).
        """
        now = self.clock.now()
        if self.machine.state is not State.IDLE or self._lock.locked():
            return
        if self._switches_at and now - self._switches_at < SWITCHES_EVERY:
            return
        async with self._lock, self.sessions() as s:
            await self._take_switches(s)
        self._show()

    async def _ask_face(self, s: AsyncSession, v: VehicleRef) -> list[Effect]:
        """face/request for the crews who may drive it; none at all: NO_CANDIDATES at once."""
        vehicle = await s.get(Vehicle, v.id)
        crews = await repo.candidate_crews(s, vehicle=vehicle) if vehicle else []
        if not crews or self.attempt_id is None:
            return self.machine.face(self.clock.now(), "NO_CANDIDATES", None)
        ask = FaceRequest(
            visit_attempt_id=self.attempt_id,
            candidates=[c.id for c in crews],
            timeout_s=self.cfg.timeouts.face_s,
        )
        self._send(FACE_REQUEST, ask)
        return []

    async def _locked_doc(self, s: AsyncSession, e: OpenGate) -> DocRef | None:
        """The bound document as it is now, row locked: two lanes may have typed the same number,
        and the first to get here wins; the cloud may have cancelled it meanwhile."""
        if e.document is None:
            return None
        q = select(Document).where(Document.id == e.document.id).with_for_update()
        row = await s.scalar(q.execution_options(populate_existing=True))
        return _doc(row) if row is not None and row.deleted_at is None else None

    async def _open(self, s: AsyncSession, e: OpenGate) -> uuid.UUID:
        site_id, lane_id = await self._db_ids(s)
        assert self.attempt_id is not None
        now = self.clock.now()
        visit = Visit(
            site_id=site_id,
            flow=e.flow,
            vehicle_id=e.vehicle.id,
            crew_id=e.crew.id if e.crew else None,
            document_id=e.document.id if e.document else None,
            in_attempt_id=self.attempt_id,
            gate_in_at=now,
            state="IN_SITE",
            flags=list(e.flags),
        )
        s.add(visit)
        if e.document is not None:  # not taken by another vehicle while this one is in
            await s.execute(
                update(Document).where(Document.id == e.document.id).values(status="IN_USE")
            )
        await s.flush()
        step = self._barrier_step(lane_id, visit.id, now)
        s.add(step)
        self._visit_id = visit.id
        self._photos.append((visit.id, "masuk"))
        self._open_barrier("IN", await self._which(s, e.vehicle.type))
        return visit.id

    async def _visit(self, s: AsyncSession, e: LoadVisit) -> VisitRef | None:
        visit = await repo.open_visit(s, e.vehicle.id)
        return await visit_ref(s, visit) if visit else None

    async def _close(self, s: AsyncSession, e: CloseVisit) -> uuid.UUID | None:
        """Visit COMPLETED, its document CONSUMED, the GR (kg) / GI (cylinders); the gate opens."""
        _, lane_id = await self._db_ids(s)
        now, v = self.clock.now(), e.visit
        if v is not None:
            visit = await s.get(Visit, v.id)
            assert visit is not None
            visit.state, visit.gate_out_at, visit.out_attempt_id = "COMPLETED", now, self.attempt_id
            visit.flags = [*visit.flags, *(f for f in e.flags if f not in visit.flags)]
            if e.qty is not None:
                s.add(_transaction(v, e.qty))
            if v.document is not None:
                await s.execute(
                    update(Document).where(Document.id == v.document.id).values(status="CONSUMED")
                )
        step = self._barrier_step(lane_id, v.id if v else None, now)
        s.add(step)
        self._visit_id = v.id if v else None
        if v is not None:
            self._photos.append((v.id, "keluar"))
        vehicle = self.machine.vehicle
        self._open_barrier("OUT", await self._which(s, vehicle.type if vehicle else None))
        return v.id if v else None

    async def _end(self, s: AsyncSession, e: EndAttempt) -> None:
        attempt = await s.get(Attempt, self.attempt_id)
        assert attempt is not None
        attempt.ended_at, attempt.outcome, attempt.flags = (
            self.clock.now(),
            e.outcome,
            list(e.flags),
        )
        if e.tag_plate is not None or self._tries:
            _, lane_id = await self._db_ids(s)
            s.add(self._camera_check(lane_id, e.tag_plate))
        self.attempt_id = None
        self.barrier = "closed"  # it closes by itself once the loop is clear (§3.4, OQ #4)

    def _camera_check(self, lane_id: uuid.UUID, tag_plate: str | None) -> GateEvent:
        """What the plate camera read of a truck, and each try, beside its tag's plate (None: no
        tag named it): the Developer's tab Cek Kamera Plat only, never the logbook nor the gate
        keeper's screen (Abel 2026-12-24/25)."""
        camera, claude = self._camera_read or (None, False)
        tag = normalize(tag_plate) if tag_plate else None

        def same(plate: str | None) -> bool | None:
            read = normalize(plate) if plate else None
            return None if read is None or tag is None else read.key == tag.key

        tries = [
            {**t.model_dump(mode="json", include=TRY_FIELDS), "same": same(t.plate)}
            for t in self._tries
        ]
        return GateEvent(
            attempt_id=self.attempt_id,
            lane_id=lane_id,
            type="ANPR",
            payload={
                "tag": tag_plate,
                "camera": camera,
                "same": same(camera),
                "claude": claude,
                "tries": tries,
            },
            ts=self.clock.now(),
        )

    def _barrier_step(
        self, lane_id: uuid.UUID, visit: uuid.UUID | None, now: datetime, action: str = "open"
    ) -> GateEvent:
        """The barrier's move for the logbook, with its basis (SOP VIII.7): AUTO, OVERRIDE (a
        HOLD allowed) or MANUAL (a step typed or recorded by hand)."""
        return GateEvent(
            attempt_id=self.attempt_id,
            visit_id=visit,
            lane_id=lane_id,
            type="BARRIER",
            payload={"action": action, "basis": self._basis()},
            ts=now,
        )

    def _basis(self) -> str:
        m = self.machine
        if "OVERRIDE" in m.flags:
            return "OVERRIDE"
        if any(r.mark == "manual" for r in checklist.rows(m)):
            return "MANUAL"
        return "AUTO"

    def _nonconformity(self, lane_id: uuid.UUID, code: str) -> Nonconformity:
        """A Ketidaksesuaian for this HOLD; its decision comes with the override (_decided)."""
        m = self.machine
        assert self.attempt_id is not None
        visit = m.visit if isinstance(m, lane_out.LaneOut) else None
        return Nonconformity(
            attempt_id=self.attempt_id,
            visit_id=visit.id if visit else None,
            lane_id=lane_id,
            gate=self.lane.direction,
            vehicle_id=m.vehicle.id if m.vehicle else None,
            check_code=code,
            reported_to="Manager SPBE" if m.rules.manager_hold else "Gate Keeper",
        )

    async def _decided(
        self, s: AsyncSession, code: str | None, action: str, reason: str, user: User | None
    ) -> None:
        """The decision on this attempt's open Ketidaksesuaian for the hold."""
        await s.flush()  # the HOLD's row, if made in this transaction
        q = (
            update(Nonconformity)
            .where(
                Nonconformity.attempt_id == self.attempt_id,
                Nonconformity.check_code == code,
                Nonconformity.decision.is_(None),
            )
            .values(
                decision=action.upper(),
                decided_by=user.id if user else None,
                decided_by_code=user.code if user else None,
                decided_by_name=user.name if user else None,
                decided_at=self.clock.now(),
                reason=reason,
            )
        )
        await s.execute(q)

    def _open_barrier(self, why: str, which: Barriers) -> None:
        self.barrier = "open"
        self._closing = None
        self._send(BARRIER_CMD, BarrierCmd(action="open", reason=f"PASS_{why}", which=which))

    async def _which(self, s: AsyncSession, vehicle_type: str | None) -> Barriers:
        """The barriers the Developer set for this vehicle type; unset, unknown or unreadable:
        both. A rule never stands between a cleared vehicle and the barrier."""
        try:
            async with s.begin_nested():  # a failed read must not spoil the pass's transaction
                rules = await repo.barrier_rules(s)
        except Exception:
            log.exception("lane %s: barrier rules unreadable, opening both", self.lane.id)
            return "both"
        match rules.get(vehicle_type or ""):
            case "left":
                return "left"
            case "right":
                return "right"
            case _:
                return "both"

    # --- the lane as the tablet sees it --------------------------------------------------------

    def snapshot(self) -> LaneSnapshot:
        m = self.machine
        v, d, c, f = m.vehicle, m.document, m.crew, m.face_result
        visit = m.visit if isinstance(m, lane_out.LaneOut) else None
        from_tag = m.plate_from_tag() and v is not None
        return LaneSnapshot(
            lane=self.lane.id,
            direction=self.lane.direction,
            state=m.state,
            since=m.since,
            attempt_id=self.attempt_id,
            flow=m.flow,
            vehicle=LaneVehicle(id=v.id, plate=v.plate, type=v.type) if v else None,
            rfid_epc=m.rfid_epc,
            plate=m.shown_plate(),
            document=LaneDocument(type=d.type, number=d.number, qty=d.qty, uom=d.uom)
            if d
            else None,
            typed_document=LaneTypedDocument(type=t.type, number=t.number, code=t.code)
            if (t := m.typed_document)
            else None,
            crew=LaneCrew(code=c.code, name=c.name) if c else None,
            face=LaneFace(reason=f.reason, score=f.score, live=f.live, hint=f.hint) if f else None,
            hold=m.hold,
            can_allow=m.state is State.HOLD and m.resume is not None,
            plate_reread=m.rereads_plate() and not from_tag,
            plate_reading=self._claude_for is not None
            and self._claude_for == self.attempt_id
            and m.plate_text is None
            and not from_tag,
            plate_source="RFID" if from_tag else self._plate_source(),
            plate_by_tag=self.lane.direction == "IN"
            and m.rfid_vehicle is not None
            and (from_tag or m.rules.plate_from_rfid),
            face_rescan=m.can_rescan_face(),
            flags=list(m.flags),
            barrier=self.arms() or self.barrier,
            barrier_up=self.left_up()
            and all(c.machine.state not in UNDER for c in (self, *self.portal)),
            visit_id=visit.id if visit else None,
            inside=self._shown_inside(),
            to_exit=self._to_exit(),
            portal_busy=self._portal_busy(),
            unknown_tag=self._shown_unknown(),
            tag_rest=self._shown_rest(),
            tag_choices=[
                LaneTagChoice(
                    vehicle_id=t.vehicle.id,
                    plate=t.vehicle.plate,
                    type=t.vehicle.type,
                    strength=t.strength,
                )
                for t in (m.candidates() if m.hold == TAG_CHOICE else [])
            ],
            tailgate=self._shown_tailgate(),
            doc_check=m.needs_document(),
            cargo_check=m.cargo_asked(),
            exit_check=m.rules.exit_check,
            exit_plate_check=m.rules.exit_plate_check,
            kir_check=m.rules.kir_check,
            voice=list(self._voice),
            voice_epoch=VOICE_EPOCH,
            audio_output=self.audio_output,
            voice_speed=self.voice_speed,
            sop=_sop_on(m),
            manager_hold=m.rules.manager_hold,
            facility_ready=m.facility_ready,
            checklist=[LaneStep(key=r.key, mark=r.mark, by=r.by) for r in checklist.rows(m)],
            loop_sensor=self.loop_sensor,
            loop_lost=self._shown_lost(),
            loop_short=m.state is State.PASSING
            and self._short_for == self.attempt_id
            and self._loop_at is None,
            mode=self.mode,
            scan_left_s=self._scan_left(),
        )

    def _plate_source(self) -> Literal["local", "backup"] | None:
        read, shown = self._read_plate, self.machine.shown_plate()
        if read is None or shown is None or read[0] != shown:
            return None
        return "backup" if read[1] else "local"

    def _shown_inside(self) -> LaneInside | None:
        if self.machine.state is not State.IDLE:
            self._inside = None  # a pass started: the notice was about before it
        if self._inside is None:
            return None
        seen, at = self._inside
        return seen if self.clock.now() - at <= INSIDE_SHOWN else None

    def _shown_unknown(self) -> str | None:
        if self.machine.state is not State.IDLE:
            self._unknown_tag = None  # a registered truck came: the other sticker does not matter
        if self._unknown_tag is None or self.clock.now() - self._unknown_tag[1] > INSIDE_SHOWN:
            return None
        return self._unknown_tag[0]

    def _shown_lost(self) -> bool:
        """The loop cannot be read, or it was lost during this pass and now sees nothing: the
        vehicle may have left meanwhile, and a loop that reads clear as before says nothing."""
        lost = self.loop_lost()
        self._lost_pass = self.machine.state is State.PASSING and (self._lost_pass or lost)
        return lost or (self._lost_pass and self._loop_at is None)

    def _shown_rest(self) -> LaneTagRest | None:
        """Idle, a tag dropped lately because its truck just passed: which one, and for how long."""
        if self.machine.state is not State.IDLE:
            self._rest_read = None
        if self._rest_read is None:
            return None
        key, plate, at, _ = self._rest_read
        left = math.ceil(self._rest_left(key).total_seconds())
        if left <= 0 or self.clock.now() - at > INSIDE_SHOWN:
            return None
        return LaneTagRest(plate=plate, left_s=left)

    def _shown_tailgate(self) -> str | None:
        """The warning stays after the loop clears: by then both trucks are through."""
        if self._tailgate is None or self.clock.now() - self._tailgate[1] > TAILGATE_SHOWN:
            return None
        return self._tailgate[0]

    def _portal_busy(self) -> bool:
        """Idle, a tag dropped lately because the portal's other lane has a truck, which it still
        has: the tablet says to wait rather than nothing happening (the tick republishes it)."""
        at = self._busy_at
        return (
            at is not None
            and self.machine.state is State.IDLE
            and self.clock.now() - at <= INSIDE_SHOWN
            and any(o.machine.state is not State.IDLE for o in self.portal)
        )

    def _show(self) -> None:
        snap = self.snapshot()
        if snap != self._shown:  # the retained `state` changes only when the lane does
            self._shown = snap
            self.bus.publish(self.lane.id, STATE, snap)

    # --- lookups -------------------------------------------------------------------------------

    async def _db_ids(self, s: AsyncSession) -> tuple[uuid.UUID, uuid.UUID]:
        """The site's and this lane's rows."""
        if self._ids is None:
            site = await repo.site_by_code(s, self.cfg.site.code)
            lane = await repo.lane_by_code(s, self.cfg.site.code, self.lane.id)
            if site is None or lane is None:  # master data not here yet
                raise Refused(503, "NO_SITE")
            self._ids = (site.id, lane.id)
        return self._ids

    def _today(self) -> date:
        return self.clock.now().astimezone(ZoneInfo(self.cfg.site.timezone)).date()

    async def _ref(self, s: AsyncSession, v: Vehicle | None) -> VehicleRef | None:
        """The vehicle as the gate decides on it; a KIR is good through its last day (site time)."""
        if v is None:
            return None
        kir_expired = v.kir_valid_until is not None and v.kir_valid_until < self._today()
        blocked = v.status == "BLOCKED"
        inactive = await repo.company_inactive(s, v)
        return VehicleRef(
            v.id, v.plate_display, v.type, blocked, kir_expired, v.company_id, inactive
        )

    async def _crew(self, crew_id: uuid.UUID) -> CrewRef | None:
        async with self.sessions() as s:
            c = await s.get(Crew, crew_id)
        if c is None:
            return None
        expired = c.license_valid_until is not None and c.license_valid_until < self._today()
        return CrewRef(c.id, c.code, c.name, expired)


async def visit_ref(s: AsyncSession, visit: Visit) -> VisitRef:
    """What lane OUT needs of a visit: its document, and what was recorded inside."""
    d = await s.get(Document, visit.document_id) if visit.document_id else None
    phases = set(
        await s.scalars(select(UnloadingParam.phase).where(UnloadingParam.visit_id == visit.id))
    )
    qc = await s.scalar(select(exists().where(QcSampling.visit_id == visit.id)))
    sop = VisitSop(
        bast_by=visit.bast_by_name if visit.bast_recorded_at else None,
        bast_manual=bool(visit.bast_manual),
        verified_by=visit.verified_by_name if visit.verified_at else None,
        gi_number=visit.gi_number,
        gi_queued_by=visit.gi_by_name if visit.gi_state == "QUEUED" else None,
    )
    return VisitRef(
        visit.id,
        visit.flow,
        _doc(d) if d else None,
        unloading_done={"START", "END"} <= phases,
        qc_done=bool(qc),
        sop=sop,
    )


def _doc(d: Document) -> DocRef:
    return DocRef(
        d.id,
        d.type,
        d.number,
        float(d.qty),
        d.uom,
        d.status,
        d.valid_from,
        d.valid_to,
        d.vehicle_id,
        d.company_id,
        d.conflict,
    )


def _transaction(v: VisitRef, qty: float) -> Transaction:
    """The Good Received (kg, skid tank) or Good Issue (cylinders, agent truck) of a visit; no
    variance against a document without a quantity."""
    d = v.document
    amount = Decimal(str(qty))
    doc_qty = doc_amount(d)
    expected = Decimal(str(doc_qty)) if doc_qty is not None else None
    return Transaction(
        visit_id=v.id,
        kind="GR" if v.flow == "RECEIVING" else "GI",
        document_id=d.id if d else None,
        qty=amount,
        uom="KG" if v.flow == "RECEIVING" else "CYL",
        qty_document=expected,
        variance=amount - expected if expected is not None else None,
    )


def _decides(user: User | None) -> bool:
    """Who may answer a HOLD while manager_hold is on: the Gate Keeper and the Developer."""
    return user is not None and user.role in DECIDERS


def _sop_on(m: LaneIn) -> bool:
    """Any SOP-OPS-002 switch on: the tablet shows the visit checklist."""
    r = m.rules
    return r.manager_hold or r.facility_check or r.crew_check or r.sop_exit


def _facility_pending(m: LaneIn) -> bool:
    """A skid tank at lane IN that has not gone past the facility step: its row follows the
    Manager's switch at once, not only after the checklist (Abel 2026-12-17)."""
    return not isinstance(m, lane_out.LaneOut) and m.facility_pending()


def _in(state: State, reason: str) -> Check:
    def check(m: LaneIn) -> None:
        if m.state is not state:
            raise Refused(409, reason)

    return check


def _exit(m: LaneIn) -> lane_out.LaneOut:
    if not isinstance(m, lane_out.LaneOut):
        raise Refused(409, "NOT_AN_OUT_LANE")
    return m

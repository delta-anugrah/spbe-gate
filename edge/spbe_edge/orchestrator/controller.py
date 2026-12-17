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
import time
import uuid
from collections import deque
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any, TypeVar, cast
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
from spbe_edge.orchestrator.gate import WAIT_FRESH, WAIT_KEPT, Gate
from spbe_edge.orchestrator.lane_in import (
    FACILITY_WAIT,
    SPELL,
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
    BARRIER_CMD,
    BARRIER_STATE,
    FACE,
    FACE_REQUEST,
    LOOP,
    RFID,
    STATE,
    Alert,
    AnprRead,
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
    LaneVehicle,
    LaneVoice,
    LaneWaiting,
    LoopState,
)
from spbe_edge.vision.anpr.plate_rules import Plate, normalize

TICK_S = 0.5  # how soon a timeout comes due
SWITCHES_EVERY = timedelta(seconds=5)  # an idle lane rereads Setelan Gate's switches this often
INSIDE_SHOWN = timedelta(seconds=30)  # how long the tablet shows a tag of a vehicle still inside
CANCELLED_AT_GATE = "CANCELLED_AT_GATE"  # a visit flag: the gate keeper closed it at lane IN
REFRESH_EVERY = timedelta(seconds=2)  # a lane waiting on the visit or the facility looks again
MANAGER = "SITE_SUPERVISOR"  # shown as Manager SPBE (migration 0016)
DEVELOPER = "DEVELOPER"
GATE_BUSY = "GATE_BUSY"  # the other lane of the same barriers has the gate
# a pass short of the barrier that nobody is asked about: gate_idle_s frees a shared gate of it
UNATTENDED = frozenset({State.IDENTIFYING, State.REJECTED})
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


class Refused(Exception):
    """A tablet action the lane cannot take now; the API answers it with `status`."""

    def __init__(self, status: int, reason: str) -> None:
        super().__init__(reason)
        self.status, self.reason = status, reason


@dataclass
class _Waiting:
    """A vehicle read while the other lane of the gate has one going through."""

    shown: LaneWaiting
    read_at: datetime  # its last read: the readers repeat a tag in view
    again: Callable[[], Awaitable[None]]  # the read once more, when the gate frees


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
            cfg.site.enforcement, lane.face_required, t.identify_s, t.checklist_s, t.face_s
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
        self._stuck_told = False
        self._handling = 0  # bus events and ticks in hand
        self._switches_at: datetime | None = None  # when Setelan Gate's switches were last read
        self._typed: dict[str, str | None] | None = None  # the number being checked, and by whom
        self._inside: tuple[LaneInside, datetime] | None = None  # and when its tag was last read
        self.speaker = speaker
        self.audio_output: AudioOutput = "tablet"
        self.loop_sensor = False  # set by start_lanes when the lane's IO module reads a loop
        # Setelan Gate's voice switches; none read yet: on, but the plate spelling (no row: off)
        self._voice_on: dict[str, bool] = {"voice_plate_spell": False}
        self._voice: deque[LaneVoice] = deque(maxlen=VOICE_KEPT)
        self._seq = 0
        self._voicing: list[tuple[uuid.UUID | None, str]] = []  # this event's clips, until commit
        self._said: tuple[uuid.UUID | None, set[str]] = (None, set())  # the attempt's clips
        self._refreshed_at: datetime | None = None  # last look at a waiting visit or facility
        self._visit_id: uuid.UUID | None = None  # the visit this pass opened or closed
        self.gate = Gate([self])  # alone, unless gate.link puts it with a lane on its barriers
        self.waiting: _Waiting | None = None
        self._on_loop: datetime | None = None  # when this pass's vehicle reached the loop
        self._missed_told = False
        self._held_told = False
        self._close_on_clear = False  # a pass ended with its vehicle on the loop: close after

    @property
    def busy(self) -> bool:
        """Something in hand: what a run on a fake clock waits for, the DB being real I/O."""
        return self._handling > 0 or self._lock.locked()

    # --- what the tablet and the bus tell the lane ---------------------------------------------

    async def arrive(self) -> None:
        """A vehicle on the loop, or the gate keeper's Kendaraan datang; refused while the other
        lane of the same barriers has one going through."""
        await self.act(lambda m, now: m.arrive(now), claim=True)

    async def leave(self, reason: str = "LOOP_CLEAR") -> None:
        """The loop is clear again: the vehicle passed, or backed out (the tablet's Selesai on a
        lane with no loop). A pass this lane opened lowers its barriers; one never opened is left
        alone, as IN and OUT may share them. With the vehicle still on the loop the close waits
        for the loop to clear."""

        def event(m: LaneIn, now: datetime) -> list[Effect]:
            if m.state is State.PASSING and self.gate.occupied:
                self._close_on_clear = True  # hard rule 3; LaneIo refuses it anyway
            elif m.state is State.PASSING:
                self._send(BARRIER_CMD, BarrierCmd(action="close", reason="LEFT"))
            return m.leave(now, reason)

        async def save(s: AsyncSession) -> None:
            if self.machine.state is State.PASSING:
                _, lane_id = await self._db_ids(s)
                s.add(self._barrier_step(lane_id, self._visit_id, self.clock.now(), "close"))

        await self.act(event, save=save)

    async def reset(self) -> None:
        """The gate keeper ends a pass started by mistake (a tag or the loop by accident), or one
        whose vehicle never went through: the lane goes back to IDLE as on a loop clear, the
        reason RESET in the logbook."""
        await self.leave("RESET")

    async def rfid(self, epc: str) -> None:
        async with self.sessions() as s:
            found = await repo.vehicle_by_epc(s, epc, blocked=True)
            visit = await repo.open_visit(s, found.id) if found is not None else None
        crossread = timedelta(seconds=self.cfg.timeouts.crossread_s)
        if self.gate.cross_read(self, epc, found.id if found else None, crossread):
            # the antennas sit close: the other lane's vehicle starts no pass here
            log.debug("lane %s: tag %s of the other lane's vehicle, not counted", self.lane.id, epc)
            return
        wrong_side = found is not None and (visit is not None) == (self.lane.direction == "IN")
        if wrong_side and self.machine.state is State.IDLE:
            # IN and OUT antennas sit side by side: the other lane's truck starts no pass here
            log.debug("lane %s: tag %s on the wrong side, not counted", self.lane.id, epc)
            if found is not None and visit is not None:  # lane IN: say so, it may be a stale visit
                seen = LaneInside(
                    visit_id=visit.id, plate=found.plate_display, gate_in_at=visit.gate_in_at
                )
                async with self._lock:
                    self._inside = seen, self.clock.now()
                    self._show()
            return
        vehicle = self._ref(found)
        try:
            await self.act(lambda m, now: m.rfid(now, epc, vehicle), claim=True)
        except Refused as e:
            if e.reason != GATE_BUSY:
                raise
            await self._wait(epc, vehicle.plate if vehicle else None, lambda: self.rfid(epc))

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
        async with self.sessions() as s:
            vehicle = self._ref(await repo.vehicle_by_plate_key(s, plate.key, blocked=True))
            user = await s.get(User, staff_id) if staff_id and (typed or arriving) else None

        def check(m: LaneIn) -> None:
            if arriving and m.state is not State.IDLE and not m._identifying():
                raise Refused(409, "NOT_IDENTIFYING")
            if reread and not m.rereads_plate():
                raise Refused(409, "NOT_REREADING")

        def event(m: LaneIn, now: datetime) -> list[Effect]:
            out = m.arrive(now) if arriving else []  # first: arriving resets the lane
            out += m.plate(now, plate.display, vehicle, read=not typed)  # typed: never spelled
            if user is not None and m.plate_text == plate.display:
                m.typed_by = user.label  # a manual identity, by this gate keeper
            return out

        again = RETRY_IDENTITY if typed or arriving or reread else frozenset()
        try:
            await self.act(event, check, again=again, claim=arriving)
        except Refused as e:
            if not arriving or e.reason != GATE_BUSY:
                raise
            shown = vehicle.plate if vehicle else plate.display
            await self._wait(None, shown, lambda: self.plate(plate, arriving=True))

    async def plate_missed(self) -> None:
        """ "Baca plat lagi" read nothing: said again, the lane unchanged."""

        def check(m: LaneIn) -> None:
            if not m.rereads_plate():
                raise Refused(409, "NOT_REREADING")

        await self.act(lambda m, now: [Say("plat_tidak_terbaca")], check, again=RETRY_IDENTITY)

    async def face(self, r: FaceResult) -> None:
        """The face service's answer, for the pass it was asked for."""
        crew = await self._crew(r.crew_id) if r.crew_id else None
        vehicle = self.machine.vehicle
        substitute = False
        if crew is not None and vehicle is not None and self.machine.rules.crew_check:
            async with self.sessions() as s:
                linked = await repo.linked_crews(s, vehicle.id)
            substitute = bool(linked) and crew.id not in linked  # 1 truck = 1 crew

        def event(m: LaneIn, now: datetime) -> list[Effect]:
            if self.attempt_id != r.attempt_id:
                return []
            return m.face(now, r.reason, crew, r.score, r.live_score, substitute)

        await self.act(event)

    async def document(self, type_: str, number: str, staff_id: uuid.UUID | None = None) -> None:
        """The SPA / LO number the gate keeper typed (again, after a DOC_* hold): found, and
        judged against the vehicle. Who typed it goes in the logbook step it causes."""
        found: list[DocRef | None] = []

        def check(m: LaneIn) -> None:
            if not m.rules.doc_check:
                raise Refused(409, "DOC_CHECK_OFF")
            if not m.awaiting_number():
                raise Refused(409, "NOT_AT_DOC_CHECK")

        async def save(s: AsyncSession) -> None:
            row = await repo.document_by_number(s, type_, number, lock=True)
            found.append(_doc(row) if row else None)
            user = await s.get(User, staff_id) if staff_id else None  # unknown: stays empty
            self._typed = {
                "type": type_,
                "number": number,
                "staff_id": str(staff_id) if staff_id else None,
                "user_code": user.code if user else None,
                "document_id": str(row.id) if row else None,
            }

        try:
            await self.act(lambda m, now: m.number(now, found[0]), check, save, again=RETRY_DOC)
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

        await self.act(lambda m, now: [], _in(State.IDLE, "LANE_BUSY"), save)

    async def retry_face(self) -> None:
        def check(m: LaneIn) -> None:
            if not m.can_rescan_face():
                raise Refused(409, "NOT_A_FACE_HOLD")

        await self.act(lambda m, now: m.retry_face(now), check, again=RETRY_FACE)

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
        """Timeouts that came due; BARRIER_STUCK once if the vehicle stays on the loop too long,
        GATE_OPEN_NO_VEHICLE once if none reaches it; a waiting vehicle gone or let through."""
        if self.waiting is not None and self.clock.now() - self.waiting.read_at > WAIT_KEPT:
            self.waiting = None  # its tag not read again: it went away (act shows it)
        await self.act(lambda m, now: [])
        await self._resume()  # a wake missed (an event that failed): at the latest now
        await self._idle_switches()
        now = self.clock.now()
        if self._refreshed_at is None or now - self._refreshed_at >= REFRESH_EVERY:
            self._refreshed_at = now
            await self.refresh()
        m = self.machine
        if m.state is State.PASSING and self._on_loop and not self.gate.occupied:
            await self.leave()  # the loop's clear came, but its leave failed: end the pass now
            return
        if self._gate_held():
            await self._held(now)
            return
        if m.state is not State.PASSING or m.since is None:
            return
        late = timedelta(seconds=self.cfg.timeouts.passing_s)
        if self._loop_missed():
            if not self._missed_told:
                self._missed_told = True
                missed = "the barrier is open but no vehicle has reached the loop"
                alert = Alert(
                    ts=now, code="GATE_OPEN_NO_VEHICLE", message=missed, severity="warning"
                )
                self.bus.publish(self.lane.id, ALERT, alert)
        elif self._on_loop or not self.loop_sensor:
            start = max(m.since, self._on_loop or m.since)  # a slow truck: from the loop
            if now - start >= late and not self._stuck_told:
                self._stuck_told = True
                stuck = "the vehicle has not cleared the loop"
                alert = Alert(ts=now, code="BARRIER_STUCK", message=stuck, severity="critical")
                self.bus.publish(self.lane.id, ALERT, alert)

    def _loop_missed(self) -> bool:
        """Barrier open pass_wait_s, and the loop never saw this pass's vehicle (stopped short)."""
        m = self.machine
        if m.state is not State.PASSING or m.since is None:
            return False
        if not self.loop_sensor or self._on_loop:
            return False
        return self.clock.now() - m.since >= timedelta(seconds=self.cfg.timeouts.pass_wait_s)

    def _gate_held(self) -> bool:
        """A pass on a shared gate that never reached the barrier (a stray tag, a reject, a truck
        that turned round): unchanged gate_idle_s, the loop readable and clear."""
        m = self.machine
        if not self.gate.shared or m.state in (State.IDLE, State.PASSING) or m.since is None:
            return False
        if not self.loop_sensor or self.gate.occupied:
            return False
        return self.clock.now() - m.since >= timedelta(seconds=self.cfg.timeouts.gate_idle_s)

    async def _held(self, now: datetime) -> None:
        """Nobody is asked about it: the pass ends (TIMEOUT), the other lane's vehicle goes. A
        HOLD, a check or a checklist waits for a person: the gate keeper is told, once, while a
        vehicle waits on the other lane, and decides."""
        code = "GATE_HELD_TIMEOUT"
        if self.machine.state in UNATTENDED:
            freed = "a pass short of the barrier ended by timeout: the gate is free"
            alert = Alert(ts=now, code=code, message=freed, severity="warning")
            self.bus.publish(self.lane.id, ALERT, alert)
            await self.leave("TIMEOUT")
            return
        others = any(c.waiting for c in self.gate.lanes if c is not self)
        if others and not self._held_told:
            self._held_told = True
            held = "the other lane waits: this pass has not reached the barrier"
            alert = Alert(ts=now, code=code, message=held, severity="warning")
            self.bus.publish(self.lane.id, ALERT, alert)

    # --- the gate shared with the other lane of the same barriers ------------------------------

    def _claim(self) -> bool:
        """The gate for a pass of this lane (synchronous: two lanes never both get it); under
        the lane's lock (act), so no event ending meanwhile frees it again."""
        gate = self.gate
        # a vehicle on the loop is this pass's only if no pass had it: not the previous one's
        unowned = bool(gate.occupied) and (gate.loop_lane is None or not gate.shared)
        if not gate.claim(self):
            return False
        if self.machine.state is State.IDLE:  # a new pass
            self._on_loop = self.clock.now() if unowned else None
            if not gate.occupied:
                self._close_on_clear = False  # no vehicle there for that close to wait on
            self.waiting = None
        return True

    async def _wait(
        self, epc: str | None, plate: str | None, again: Callable[[], Awaitable[None]]
    ) -> None:
        """The other lane has the gate: this vehicle waits, shown on the tablet."""
        now, w = self.clock.now(), self.waiting
        same = w is not None and (w.shown.epc, w.shown.plate) == (epc, plate)
        since = w.shown.since if w is not None and same else now
        async with self._lock:
            self.waiting = _Waiting(LaneWaiting(epc=epc, plate=plate, since=since), now, again)
            self._show()

    async def _resume(self) -> None:
        """The gate free for this lane: its waiting vehicle starts its pass if it was read just
        now (else it is forgotten)."""
        w = self.waiting
        if w is None or self.gate.busy_for(self):
            return
        self.waiting = None
        try:
            if self.clock.now() - w.read_at <= WAIT_FRESH:
                await w.again()
            else:
                async with self._lock:
                    self._show()
        except Refused:
            pass  # the lane has no use for it now, as on the bus
        except Exception:  # the other lane's event must not fail for this one
            log.exception("lane %s: waiting vehicle failed to start", self.lane.id)

    async def _wake(self) -> None:
        """The gate freed: each lane's waiting vehicle may go."""
        for lane in self.gate.lanes:
            await lane._resume()

    def _idle(self, before: tuple[State, str | None, uuid.UUID | None] | None) -> bool:
        """After an event: a pass that ended leaves its vehicle noted and the gate free; True if
        the gate was freed."""
        if self.machine.state is not State.IDLE:
            return False
        if before is not None and before[0] is not State.IDLE:
            self.gate.passed(self.lane.id, before[1], before[2], self.clock.now())
        return self.gate.release(self)

    # --- the bus -------------------------------------------------------------------------------

    async def run(self) -> None:
        """Take what the devices and services publish for this lane, and let its timeouts come
        due, until cancelled."""
        lane = self.lane.id
        with (
            self.bus.subscribe(lane, RFID) as rfid,
            self.bus.subscribe(lane, LOOP) as loop,
            self.bus.subscribe(lane, ANPR) as anpr,
            self.bus.subscribe(lane, FACE) as face,
            self.bus.subscribe(lane, BARRIER_STATE) as barrier,
        ):
            async with asyncio.TaskGroup() as tasks:
                tasks.create_task(self._each(rfid, lambda e: self.rfid(e.epc)))
                tasks.create_task(self._each(loop, self._loop))
                tasks.create_task(self._each(anpr, self._anpr))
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

    async def _loop(self, e: LoopState) -> None:
        """The loop under the barriers. Lanes on one loop all hear it: the gate takes the change
        once, for the lane whose vehicle it is. On its own a lane starts a pass on it (as ever);
        on a shared gate the loop starts none, a tag does. A pass ends on the clear only once its
        vehicle has been on the loop: a truck stopped short keeps the barrier open."""
        occupied, gate = e.state == "occupied", self.gate
        changed = gate.loop(self.lane.id, occupied)
        if occupied and not e.unknown and gate.unknown:  # the board is back, a vehicle was there
            gate.unknown, changed = False, True
        if not changed:
            return  # the other lane's IO said it first, or nothing changed
        if occupied and e.unknown:
            gate.unknown = True  # the board unreadable: busy (no close, no claim), no vehicle
            return
        if occupied:
            lane = gate.holder or (None if gate.shared else self)
            gate.loop_lane = lane
            if lane is not None:
                lane._on_loop = lane.clock.now()
                if not gate.shared:
                    await lane.arrive()
            return
        gate.unknown = False
        lane, gate.loop_lane = gate.loop_lane or gate.holder, None
        if lane is not None and lane._close_on_clear:
            lane._close_on_clear = False
            if lane.machine.state is not State.PASSING:  # a new pass opened it: not onto its truck
                close = BarrierCmd(action="close", reason="LEFT")
                self.bus.publish(lane.lane.id, BARRIER_CMD, close)
        if lane is not None and lane._on_loop:
            await lane.leave()
        await self._wake()

    async def _anpr(self, e: AnprRead) -> None:
        if e.attempt_id is not None and e.attempt_id != self.attempt_id:
            return  # read for a pass that has ended
        if (p := normalize(e.plate)) is not None:
            await self.plate(p)

    async def _barrier(self, e: BarrierState) -> None:
        async with self._lock:
            self.barrier = e.state
            self._show()

    # --- one event, one transaction ------------------------------------------------------------

    async def act(
        self,
        event: Event,
        check: Check | None = None,
        save: Save | None = None,
        again: frozenset[str] = frozenset(),
        claim: bool = False,
    ) -> None:
        """Any timeout that came due, then `event`: `check` may refuse it, `save` records what the
        tablet sent in the same transaction as the event's effects. `again`: the failure clips
        this explicit retry may say again, once it is committed. `claim`: the event may start a
        pass, so it first takes the gate (Refused GATE_BUSY if the other lane has it). A pass that
        ends frees the gate for the other lane of the same barriers."""
        before: tuple[State, str | None, uuid.UUID | None] | None = None
        try:
            async with self._lock:
                m = self.machine
                v = m.vehicle or m.plate_vehicle  # a plate-only pass is noted by its vehicle too
                before = m.state, m.rfid_epc, v.id if v else None
                if claim and not self._claim():
                    raise Refused(409, GATE_BUSY)
                await self._run(lambda m, now: m.tick(now))
                await self._run(event, check, save, again)
                self._show()
        finally:
            if self._idle(before):
                await self._wake()  # also when the event was refused

    async def _run(
        self,
        event: Event,
        check: Check | None = None,
        save: Save | None = None,
        again: frozenset[str] = frozenset(),
    ) -> None:
        kept = copy.deepcopy(self.machine), self.attempt_id, self._attempt_vehicle, self.barrier
        self._outgoing, self._voicing = [], []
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
            self._missed_told = self._held_told = False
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
            if t.reason != FACILITY_WAIT:  # a wait, not a failed check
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
            manager_hold=on["manager_hold"],
            facility_check=on["facility_check"],
            crew_check=on["crew_check"],
            sop_exit=on["sop_exit"],
        )
        m.facility_ready = await repo.facility_ready(s)
        self._voice_on = {k: v for k, v in on.items() if k.startswith("voice_")}
        self.audio_output = cast(AudioOutput, await repo.audio_output(s))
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
        self.attempt_id = None
        self.barrier = "closed"  # it closes by itself once the loop is clear (§3.4, OQ #4)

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
        return LaneSnapshot(
            lane=self.lane.id,
            direction=self.lane.direction,
            state=m.state,
            since=m.since,
            attempt_id=self.attempt_id,
            flow=m.flow,
            vehicle=LaneVehicle(id=v.id, plate=v.plate, type=v.type) if v else None,
            rfid_epc=m.rfid_epc,
            plate=m.plate_text,
            document=LaneDocument(type=d.type, number=d.number, qty=d.qty, uom=d.uom)
            if d
            else None,
            crew=LaneCrew(code=c.code, name=c.name) if c else None,
            face=LaneFace(reason=f.reason, score=f.score, live=f.live) if f else None,
            hold=m.hold,
            can_allow=m.state is State.HOLD and m.resume is not None,
            plate_reread=m.rereads_plate(),
            face_rescan=m.can_rescan_face(),
            flags=list(m.flags),
            barrier=self.barrier,
            visit_id=visit.id if visit else None,
            inside=self._shown_inside(),
            doc_check=m.rules.doc_check,
            cargo_check=m.cargo_asked(),
            exit_check=m.rules.exit_check,
            exit_plate_check=m.rules.exit_plate_check,
            kir_check=m.rules.kir_check,
            voice=list(self._voice),
            voice_epoch=VOICE_EPOCH,
            audio_output=self.audio_output,
            sop=_sop_on(m),
            manager_hold=m.rules.manager_hold,
            facility_ready=m.facility_ready,
            checklist=[LaneStep(key=r.key, mark=r.mark, by=r.by) for r in checklist.rows(m)],
            loop_sensor=self.loop_sensor,
            waiting=self.waiting.shown if self.waiting and m.state is State.IDLE else None,
            loop_missed=self._loop_missed(),
        )

    def _shown_inside(self) -> LaneInside | None:
        if self.machine.state is not State.IDLE:
            self._inside = None  # a pass started: the notice was about before it
        if self._inside is None:
            return None
        seen, at = self._inside
        return seen if self.clock.now() - at <= INSIDE_SHOWN else None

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

    def _ref(self, v: Vehicle | None) -> VehicleRef | None:
        """The vehicle as the gate decides on it; a KIR is good through its last day (site time)."""
        if v is None:
            return None
        kir_expired = v.kir_valid_until is not None and v.kir_valid_until < self._today()
        blocked = v.status == "BLOCKED"
        return VehicleRef(v.id, v.plate_display, v.type, blocked, kir_expired, v.company_id)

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
    """Who may answer a HOLD while manager_hold is on: the Manager SPBE (also as an extra role)
    and the Developer."""
    return user is not None and (user.holds(MANAGER) or user.role == DEVELOPER)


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

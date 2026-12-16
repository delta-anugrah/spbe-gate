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
from dataclasses import replace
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
    Override,
    QcSampling,
    Transaction,
    UnloadingParam,
    User,
    Vehicle,
    Visit,
)
from spbe_edge.devices.base import Speaker
from spbe_edge.orchestrator import lane_out
from spbe_edge.orchestrator.lane_in import (
    FACE_HOLDS,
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
    LaneVehicle,
    LaneVoice,
    LoopState,
)
from spbe_edge.vision.anpr.plate_rules import Plate, normalize

TICK_S = 0.5  # how soon a timeout comes due
SWITCHES_EVERY = timedelta(seconds=5)  # an idle lane rereads Setelan Gate's switches this often
INSIDE_SHOWN = timedelta(seconds=30)  # how long the tablet shows a tag of a vehicle still inside
CANCELLED_AT_GATE = "CANCELLED_AT_GATE"  # a visit flag: the gate keeper closed it at lane IN
VOICE_KEPT = 20  # the snapshot's last voice clips
VOICE_EPOCH = uuid.uuid4().hex  # this edge process: the tablet sees a restart when it changes
# the failure clips an explicit retry by the gate keeper may say again (successes stay once)
RETRY_IDENTITY = frozenset({"rfid_tidak_valid", "plat_tidak_terbaca"})
RETRY_DOC = frozenset({"dokumen_tidak_valid"})
RETRY_FACE = frozenset({"wajah_tidak_terdaftar"})
# a clip's first word: the Setelan Gate switch that lets it play
VOICE_SWITCH = {
    "rfid": "voice_rfid",
    "plat": "voice_plate",
    "dokumen": "voice_doc",
    "wajah": "voice_face",
    "gerbang": "voice_gate",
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
        self._voice_on: dict[str, bool] = {}  # Setelan Gate's voice switches; none read yet: on
        self._voice: deque[LaneVoice] = deque(maxlen=VOICE_KEPT)
        self._seq = 0
        self._voicing: list[tuple[uuid.UUID | None, str]] = []  # this event's clips, until commit
        self._said: tuple[uuid.UUID | None, set[str]] = (None, set())  # the attempt's clips

    @property
    def busy(self) -> bool:
        """Something in hand: what a run on a fake clock waits for, the DB being real I/O."""
        return self._handling > 0 or self._lock.locked()

    # --- what the tablet and the bus tell the lane ---------------------------------------------

    async def arrive(self) -> None:
        """A vehicle on the loop."""
        await self.act(lambda m, now: m.arrive(now))

    async def leave(self) -> None:
        """The loop is clear again: the vehicle passed, or backed out. A pass this lane opened
        lowers its barriers; one never opened is left alone, as IN and OUT may share them."""

        def event(m: LaneIn, now: datetime) -> list[Effect]:
            if m.state is State.PASSING:  # LaneIo still refuses it onto an occupied loop
                self._send(BARRIER_CMD, BarrierCmd(action="close", reason="LEFT"))
            return m.leave(now)

        await self.act(event)

    async def reset(self) -> None:
        """The gate keeper ends a pass started by mistake (a tag or the loop by accident): the lane
        goes back to IDLE as on a loop clear, the reason RESET in the logbook."""
        await self.act(lambda m, now: m.leave(now, "RESET"))

    async def rfid(self, epc: str) -> None:
        async with self.sessions() as s:
            found = await repo.vehicle_by_epc(s, epc, blocked=True)
            visit = await repo.open_visit(s, found.id) if found is not None else None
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
        await self.act(lambda m, now: m.rfid(now, epc, vehicle))

    async def plate(self, plate: Plate, *, arriving: bool = False, typed: bool = False) -> None:
        """A plate the ANPR read or the gate keeper typed. `arriving` (a truck photo): it brings
        the vehicle to an idle lane, and is refused once the lane is past identifying. `typed`
        or `arriving` is the gate keeper's own retry: a failed identity may be said again."""
        async with self.sessions() as s:
            vehicle = self._ref(await repo.vehicle_by_plate_key(s, plate.key, blocked=True))

        def check(m: LaneIn) -> None:
            if arriving and m.state is not State.IDLE and not m._identifying():
                raise Refused(409, "NOT_IDENTIFYING")

        def event(m: LaneIn, now: datetime) -> list[Effect]:
            return [*(m.arrive(now) if arriving else []), *m.plate(now, plate.display, vehicle)]

        await self.act(event, check, again=RETRY_IDENTITY if typed or arriving else frozenset())

    async def face(self, r: FaceResult) -> None:
        """The face service's answer, for the pass it was asked for."""
        crew = await self._crew(r.crew_id) if r.crew_id else None

        def event(m: LaneIn, now: datetime) -> list[Effect]:
            if self.attempt_id != r.attempt_id:
                return []
            return m.face(now, r.reason, crew, r.score, r.live_score)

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
            if m.state is not State.HOLD or m.hold not in FACE_HOLDS:
                raise Refused(409, "NOT_A_FACE_HOLD")

        await self.act(lambda m, now: m.retry_face(now), check, again=RETRY_FACE)

    async def exit_qty(self, qty: float | None) -> None:
        """Lane OUT: the agent truck's filled cylinders (against its LO), or the skid tank's kg
        received (None: the SPA's, OQ #14), for the Good Issue / Good Received."""

        def check(m: LaneIn) -> None:
            _exit(m)
            _in(State.EXIT_CHECK, "NOT_AT_EXIT_CHECK")(m)
            if m.flow == "DISPATCH" and qty is None:
                raise Refused(422, "QTY_REQUIRED")

        await self.act(lambda m, now: _exit(m).exit(now, qty), check)

    async def recheck(self) -> None:
        """Lane OUT: look at the visit again (the readings or the QC were recorded meanwhile), or
        count again after QTY_MISMATCH."""

        def check(m: LaneIn) -> None:
            if m.state is not State.HOLD or m.hold not in lane_out.RECHECKS:
                raise Refused(409, "NOT_A_VISIT_HOLD")

        await self.act(lambda m, now: _exit(m).recheck(now), check)

    async def tick(self) -> None:
        """Timeouts that came due; BARRIER_STUCK once if the vehicle stays on the loop too long."""
        await self.act(lambda m, now: [])
        await self._idle_switches()
        m, now = self.machine, self.clock.now()
        late = timedelta(seconds=self.cfg.timeouts.passing_s)
        if m.state is State.PASSING and m.since and now - m.since >= late and not self._stuck_told:
            self._stuck_told = True
            stuck = "the vehicle has not cleared the loop"
            alert = Alert(ts=now, code="BARRIER_STUCK", message=stuck, severity="critical")
            self.bus.publish(self.lane.id, ALERT, alert)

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
        await (self.arrive() if e.state == "occupied" else self.leave())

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
        if not self._voice_on.get(VOICE_SWITCH[clip.split("_", 1)[0]], True):
            return
        if self._said[0] != attempt:
            self._said = (attempt, set())
        if clip in self._said[1]:
            return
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
        )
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
        self, lane_id: uuid.UUID, visit: uuid.UUID | None, now: datetime
    ) -> GateEvent:
        return GateEvent(
            attempt_id=self.attempt_id,
            visit_id=visit,
            lane_id=lane_id,
            type="BARRIER",
            payload={"action": "open"},
            ts=now,
        )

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
            flags=list(m.flags),
            barrier=self.barrier,
            visit_id=visit.id if visit else None,
            inside=self._shown_inside(),
            doc_check=m.rules.doc_check,
            cargo_check=m.cargo_asked(),
            exit_check=m.rules.exit_check,
            kir_check=m.rules.kir_check,
            voice=list(self._voice),
            voice_epoch=VOICE_EPOCH,
            audio_output=self.audio_output,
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
    return VisitRef(
        visit.id,
        visit.flow,
        _doc(d) if d else None,
        unloading_done={"START", "END"} <= phases,
        qc_done=bool(qc),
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


def _in(state: State, reason: str) -> Check:
    def check(m: LaneIn) -> None:
        if m.state is not state:
            raise Refused(409, reason)

    return check


def _exit(m: LaneIn) -> lane_out.LaneOut:
    if not isinstance(m, lane_out.LaneOut):
        raise Refused(409, "NOT_AN_OUT_LANE")
    return m

"""The gate lanes for the tablet (SPEC-EDGE §4, §7). A LaneService per lane runs its state machine
(orchestrator/lane_in.py, lane_out.py) and carries out the effects: the DB lookups, the plate read
and the face check on the lane's cameras, the visit (opened at IN, closed at OUT with its Good
Received / Good Issue), and the logbook (gate_events).

Until the device drivers exist (M2/M7), the tablet reports the loop (arrive/leave), the RFID tag
(a desk reader or typed) and, if the ANPR misses, the plate; the barrier is simulated. Timeouts
come due as the tablet polls the lane."""

import asyncio
import logging
import re
import time
import uuid
from collections.abc import Awaitable, Callable, Coroutine
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Annotated, Any, Literal, cast
from zoneinfo import ZoneInfo

from fastapi import APIRouter, File, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import exists, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from spbe_edge.api import face as face_api
from spbe_edge.api.deps import Services, Svc
from spbe_edge.config import LaneConfig
from spbe_edge.db import repo
from spbe_edge.db.models import (
    Attempt,
    Checklist,
    Document,
    GateEvent,
    Override,
    QcSampling,
    Transaction,
    UnloadingParam,
    Vehicle,
    Visit,
)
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
    State,
    Transition,
    VehicleRef,
    VisitRef,
)
from spbe_edge.vision.anpr.pipeline import read_frame, read_plate
from spbe_edge.vision.anpr.plate_rules import normalize
from spbe_edge.vision.face.verifier import verify

router = APIRouter(prefix="/lanes")
EPC = re.compile(r"[0-9A-F]{8,64}")  # hex; a Gen2 tag's EPC is usually 96 bits, 24 characters
log = logging.getLogger(__name__)
Event = Callable[[LaneIn, datetime], list[Effect]]


def _now() -> datetime:
    return datetime.now(UTC)


def _epc(raw: str) -> str:
    """A tag as the reader or its label prints it; the web app registers tags with the same rule."""
    epc = re.sub(r"[\s:-]", "", raw).upper()
    if not EPC.fullmatch(epc):
        raise HTTPException(422, {"reason": "BAD_EPC"})
    return epc


def _today(svc: Services) -> date:
    return _now().astimezone(ZoneInfo(svc.cfg.site.timezone)).date()


def _ref(v: Vehicle | None, svc: Services) -> VehicleRef | None:
    """The vehicle as the gate decides on it; a KIR is valid through its last day (site time)."""
    if v is None:
        return None
    kir_expired = v.kir_valid_until is not None and v.kir_valid_until < _today(svc)
    return VehicleRef(v.id, v.plate_display, v.type, v.status == "BLOCKED", kir_expired)


class LaneService:
    def __init__(self, svc: Services, lane: LaneConfig) -> None:
        t = svc.cfg.timeouts
        rules = Rules(svc.cfg.site.enforcement, lane.face_required, t.identify_s, t.checklist_s)
        machine = lane_out.LaneOut(rules) if lane.direction == "OUT" else LaneIn(rules)
        self.svc, self.lane, self.machine = svc, lane, machine
        self.attempt_id: uuid.UUID | None = None
        self.barrier = "closed"  # simulated until the IO driver (M7)
        self._lock = asyncio.Lock()
        self._jobs: set[asyncio.Task[None]] = set()
        self._ids: tuple[uuid.UUID, uuid.UUID] | None = None  # site, lane rows
        self._attempt_vehicle: uuid.UUID | None = None

    async def act(
        self,
        event: Event,
        check: Callable[[LaneIn], None] | None = None,
        save: Callable[[], Awaitable[None]] | None = None,
    ) -> None:
        """One event on the machine, after any timeout that came due: `check` may refuse it,
        `save` records what the tablet sent, both before the machine moves on."""
        async with self._lock:
            await self._apply(self.machine.tick(_now()))
            if check is not None:
                check(self.machine)
            if save is not None:
                await save()
            await self._apply(event(self.machine, _now()))

    async def stop(self) -> None:
        for job in list(self._jobs):
            job.cancel()
        await asyncio.gather(*self._jobs, return_exceptions=True)

    async def db_ids(self) -> tuple[uuid.UUID, uuid.UUID]:
        """The site's and this lane's rows."""
        if self._ids is None:
            async with self.svc.sessions() as s:
                site = await repo.site_by_code(s, self.svc.cfg.site.code)
                lane = await repo.lane_by_code(s, self.svc.cfg.site.code, self.lane.id)
            if site is None or lane is None:  # master data not here yet
                raise HTTPException(503, {"reason": "NO_SITE"})
            self._ids = (site.id, lane.id)
        return self._ids

    # --- the machine's effects ----------------------------------------------------------------

    async def _apply(self, effects: list[Effect]) -> None:
        for e in effects:
            if isinstance(e, Transition):
                await self._log(e)
            elif isinstance(e, LoadDocuments):
                await self._apply(self.machine.documents(_now(), await self._documents(e.vehicle)))
            elif isinstance(e, CheckFace):
                self._spawn(self._check_face(e.vehicle, self.attempt_id))
            elif isinstance(e, OpenGate):
                visit_id = await self._open(e)
                await self._apply(self.machine.opened(_now(), visit_id))
            elif isinstance(e, LoadVisit):
                await self._apply(_exit(self.machine).visit_found(_now(), await self._visit(e)))
            elif isinstance(e, CloseVisit):
                await self._apply(self.machine.opened(_now(), await self._close(e)))
            elif isinstance(e, EndAttempt):
                await self._end(e)

    async def _log(self, t: Transition) -> None:
        _, lane_id = await self.db_ids()
        m, now = self.machine, _now()
        async with self.svc.sessions() as s, s.begin():
            if t.before is State.IDLE:  # a vehicle at the gate: a new attempt
                attempt = Attempt(lane_id=lane_id, started_at=now)
                s.add(attempt)
                await s.flush()
                self.attempt_id, self._attempt_vehicle = attempt.id, None
            if m.vehicle is not None and m.vehicle.id != self._attempt_vehicle:
                await s.execute(
                    update(Attempt)
                    .where(Attempt.id == self.attempt_id)
                    .values(vehicle_id=m.vehicle.id)
                )
                self._attempt_vehicle = m.vehicle.id
            s.add(
                GateEvent(
                    attempt_id=self.attempt_id,
                    lane_id=lane_id,
                    type="STATE_CHANGE",
                    payload={
                        "from": t.before,
                        "to": t.after,
                        "reason": t.reason,
                        "flags": list(m.flags),
                    },
                    ts=now,
                )
            )
        if t.before is State.IDLE and self.svc.anpr is not None:
            self._spawn(self._read_plate(self.attempt_id))

    async def _documents(self, v: VehicleRef) -> list[DocRef]:
        site_id, _ = await self.db_ids()
        async with self.svc.sessions() as s:
            vehicle = await s.get(Vehicle, v.id)
            docs = (
                await repo.active_documents(s, site_id=site_id, vehicle=vehicle, now=_now())
                if vehicle
                else []
            )
        return [DocRef(d.id, d.type, d.number, float(d.qty), d.uom) for d in docs]

    async def _open(self, e: OpenGate) -> uuid.UUID:
        site_id, lane_id = await self.db_ids()
        assert self.attempt_id is not None
        now = _now()
        async with self.svc.sessions() as s, s.begin():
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
            if e.document is not None:  # not offered to another vehicle while this one is in
                await s.execute(
                    update(Document).where(Document.id == e.document.id).values(status="IN_USE")
                )
            await s.flush()
            s.add(
                GateEvent(
                    attempt_id=self.attempt_id,
                    visit_id=visit.id,
                    lane_id=lane_id,
                    type="BARRIER",
                    payload={"action": "open", "simulated": True},
                    ts=now,
                )
            )
            visit_id = visit.id
        self.barrier = "open"
        return visit_id

    async def _visit(self, e: LoadVisit) -> VisitRef | None:
        async with self.svc.sessions() as s:
            visit = await repo.open_visit(s, e.vehicle.id)
            return await visit_ref(s, visit) if visit else None

    async def _close(self, e: CloseVisit) -> uuid.UUID | None:
        """Visit COMPLETED, its document CONSUMED, the GR (kg) / GI (cylinders); the gate opens."""
        _, lane_id = await self.db_ids()
        now, v = _now(), e.visit
        async with self.svc.sessions() as s, s.begin():
            if v is not None:
                visit = await s.get(Visit, v.id)
                assert visit is not None
                visit.state, visit.gate_out_at = "COMPLETED", now
                visit.out_attempt_id = self.attempt_id
                visit.flags = [*visit.flags, *(f for f in e.flags if f not in visit.flags)]
                d = v.document
                if e.qty is not None:
                    qty = Decimal(str(e.qty))
                    doc_qty = Decimal(str(d.qty)) if d else None
                    s.add(
                        Transaction(
                            visit_id=v.id,
                            kind="GR" if v.flow == "RECEIVING" else "GI",
                            document_id=d.id if d else None,
                            qty=qty,
                            uom="KG" if v.flow == "RECEIVING" else "CYL",
                            qty_document=doc_qty,
                            variance=qty - doc_qty if doc_qty is not None else None,
                        )
                    )
                if d is not None:
                    await s.execute(
                        update(Document).where(Document.id == d.id).values(status="CONSUMED")
                    )
            s.add(
                GateEvent(
                    attempt_id=self.attempt_id,
                    visit_id=v.id if v else None,
                    lane_id=lane_id,
                    type="BARRIER",
                    payload={"action": "open", "simulated": True},
                    ts=now,
                )
            )
        self.barrier = "open"
        return v.id if v else None

    async def _end(self, e: EndAttempt) -> None:
        async with self.svc.sessions() as s, s.begin():
            await s.execute(
                update(Attempt)
                .where(Attempt.id == self.attempt_id)
                .values(ended_at=_now(), outcome=e.outcome, flags=list(e.flags))
            )
        self.attempt_id = None
        self.barrier = "closed"  # the barrier closes itself once the loop is clear (§3.4)
        for job in self._jobs:
            job.cancel()  # a face check or plate read for a vehicle that has gone

    # --- background reads, applied only to the attempt they were started for ----------------

    def _spawn(self, work: Coroutine[Any, Any, None]) -> None:
        job = asyncio.create_task(work)
        self._jobs.add(job)
        job.add_done_callback(self._jobs.discard)

    async def _check_face(self, v: VehicleRef, attempt: uuid.UUID | None) -> None:
        try:
            reason, crew, score, live = await self._face(v)
        except Exception:  # the lane must not hang in FACE_CHECK: report it timed out
            log.exception("face check failed on lane %s", self.lane.id)
            reason, crew, score, live = "TIMEOUT", None, 0.0, 0.0
        async with self._lock:
            if self.attempt_id == attempt:
                await self._apply(self.machine.face(_now(), reason, crew, score, live))

    async def _face(self, v: VehicleRef) -> tuple[str, CrewRef | None, float, float]:
        async with self.svc.sessions() as s:
            vehicle = await s.get(Vehicle, v.id)
            crews = await repo.candidate_crews(s, vehicle=vehicle) if vehicle else []
            templates = (
                await face_api._candidates(s, self.svc, [c.id for c in crews]) if crews else {}
            )
        if not templates or self.lane.face_camera is None:
            return "NO_CANDIDATES", None, 0.0, 0.0
        camera = self.svc.cameras.get(self.lane.face_camera)
        deadline = time.monotonic() + self.svc.cfg.timeouts.face_s
        r = await verify(camera, templates, self.svc.cfg.face, deadline, self.svc.face)
        today = _today(self.svc)
        crew = next(
            (
                CrewRef(
                    c.id,
                    c.code,
                    c.name,
                    c.license_valid_until is not None and c.license_valid_until < today,
                )
                for c in crews
                if str(c.id) == r.crew_id
            ),
            None,
        )
        return r.reason, crew, r.score, r.live_score

    async def _read_plate(self, attempt: uuid.UUID | None) -> None:
        assert self.svc.anpr is not None
        detector, ocr = self.svc.anpr
        camera = self.svc.cameras.get(self.lane.anpr_camera)
        r = await read_plate(camera, detector, ocr, self.svc.cfg.anpr)
        if r is None:
            return  # no plate in view: the tag decides, flagged ANPR_MISS
        async with self.svc.sessions() as s:
            vehicle = _ref(await repo.vehicle_by_plate_key(s, r.key, blocked=True), self.svc)
        async with self._lock:
            if self.attempt_id == attempt:
                await self._apply(self.machine.plate(_now(), r.plate, vehicle))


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
        DocRef(d.id, d.type, d.number, float(d.qty), d.uom) if d else None,
        unloading_done={"START", "END"} <= phases,
        qc_done=bool(qc),
    )


def _exit(m: LaneIn) -> lane_out.LaneOut:
    if not isinstance(m, lane_out.LaneOut):
        raise HTTPException(409, {"reason": "NOT_AN_OUT_LANE"})
    return m


# --- API ----------------------------------------------------------------------------------------


class LaneInfo(BaseModel):
    id: str
    direction: str
    purpose: str
    face_required: bool


class VehicleOut(BaseModel):
    id: uuid.UUID
    plate: str
    type: str


class DocumentOut(BaseModel):
    type: str
    number: str
    qty: float
    uom: str


class CrewOut(BaseModel):
    code: str
    name: str


class FaceOut(BaseModel):
    reason: str
    score: float
    live: float


class LaneOut(BaseModel):
    lane: str
    direction: str  # IN | OUT
    state: str
    since: datetime | None
    flow: str | None  # RECEIVING (skid tank) | DISPATCH (agent truck)
    vehicle: VehicleOut | None
    rfid_epc: str | None
    plate: str | None  # read by the ANPR or typed
    document: DocumentOut | None
    crew: CrewOut | None
    face: FaceOut | None
    hold: str | None
    can_allow: bool  # the HOLD can be allowed (not for an unknown vehicle)
    flags: list[str]
    barrier: str  # open | closed (simulated)
    visit_id: uuid.UUID | None  # lane OUT: the open visit found for the vehicle


class PlateReadOut(BaseModel):
    conf: float
    raw_text: str  # what the OCR saw, before the Indonesian plate rules


class PlatePhotoOut(LaneOut):
    plate_read: PlateReadOut


class RfidIn(BaseModel):
    epc: str


class PlateIn(BaseModel):
    plate: str


class ChecklistIn(BaseModel):
    apd_ok: bool
    seal_ok: bool | None = None  # skid tank
    qty_ok: bool | None = None  # agent truck
    notes: str | None = Field(default=None, max_length=500)


class ExitQtyIn(BaseModel):
    qty: float | None = Field(default=None, gt=0)  # cylinders (required) or kg (None: the SPA's)


class OverrideIn(BaseModel):
    action: Literal["allow", "reject"]
    reason: str = Field(min_length=10, max_length=500)  # says why, for the logbook


def _lane(svc: Services, lane_id: str) -> LaneService:
    found = svc.lanes.get(lane_id)
    if found is None:
        cfg = next((c for c in svc.cfg.lanes if c.id == lane_id), None)
        if cfg is None:
            raise HTTPException(404, {"reason": "UNKNOWN_LANE"})
        found = svc.lanes[lane_id] = LaneService(svc, cfg)
    return cast(LaneService, found)


def _out(lane: LaneService) -> LaneOut:
    m = lane.machine
    v, d, c, f = m.vehicle, m.document, m.crew, m.face_result
    visit = m.visit if isinstance(m, lane_out.LaneOut) else None
    return LaneOut(
        lane=lane.lane.id,
        direction=lane.lane.direction,
        state=m.state,
        since=m.since,
        flow=m.flow,
        vehicle=VehicleOut(id=v.id, plate=v.plate, type=v.type) if v else None,
        rfid_epc=m.rfid_epc,
        plate=m.plate_text,
        document=DocumentOut(type=d.type, number=d.number, qty=d.qty, uom=d.uom) if d else None,
        crew=CrewOut(code=c.code, name=c.name) if c else None,
        face=FaceOut(reason=f.reason, score=f.score, live=f.live) if f else None,
        hold=m.hold,
        can_allow=m.state is State.HOLD and m.resume is not None,
        flags=list(m.flags),
        barrier=lane.barrier,
        visit_id=visit.id if visit else None,
    )


def _require(state: State, reason: str) -> Callable[[LaneIn], None]:
    def check(m: LaneIn) -> None:
        if m.state is not state:
            raise HTTPException(409, {"reason": reason})

    return check


async def stop_lanes(svc: Services) -> None:
    """Cancel the lanes' background reads (shutdown, tests)."""
    for lane in list(svc.lanes.values()):
        await cast(LaneService, lane).stop()


@router.get("")
async def list_lanes(svc: Svc) -> list[LaneInfo]:
    return [
        LaneInfo(id=c.id, direction=c.direction, purpose=c.purpose, face_required=c.face_required)
        for c in svc.cfg.lanes
    ]


@router.get("/{lane_id}")
async def lane_state(lane_id: str, svc: Svc) -> LaneOut:
    lane = _lane(svc, lane_id)
    await lane.act(lambda m, now: [])  # timeouts come due as the tablet polls
    return _out(lane)


@router.post("/{lane_id}/arrive")
async def arrive(lane_id: str, svc: Svc) -> LaneOut:
    """A vehicle on the loop (simulated until the IO driver)."""
    lane = _lane(svc, lane_id)
    await lane.act(lambda m, now: m.arrive(now))
    return _out(lane)


@router.post("/{lane_id}/rfid")
async def rfid(lane_id: str, body: RfidIn, svc: Svc) -> LaneOut:
    """A tag read: a desk reader typing into the tablet, until the gate reader's driver."""
    lane, epc = _lane(svc, lane_id), _epc(body.epc)
    async with svc.sessions() as s:
        vehicle = _ref(await repo.vehicle_by_epc(s, epc, blocked=True), svc)
    await lane.act(lambda m, now: m.rfid(now, epc, vehicle))
    return _out(lane)


@router.post("/{lane_id}/plate")
async def plate(lane_id: str, body: PlateIn, svc: Svc) -> LaneOut:
    """A plate typed by the gate keeper (the ANPR's own reads arrive by themselves)."""
    lane = _lane(svc, lane_id)
    if (p := normalize(body.plate)) is None:
        raise HTTPException(422, {"reason": "BAD_PLATE"})
    async with svc.sessions() as s:
        vehicle = _ref(await repo.vehicle_by_plate_key(s, p.key, blocked=True), svc)
    await lane.act(lambda m, now: m.plate(now, p.display, vehicle))
    return _out(lane)


@router.post("/{lane_id}/plate-photo")
async def plate_photo(
    lane_id: str, svc: Svc, photo: Annotated[UploadFile, File()]
) -> PlatePhotoOut:
    """A truck photo read the way the lane's ANPR camera would read a frame (simulation, until the
    gate camera is in). On an idle lane the truck arrives with it. The photo is not kept."""
    lane = _lane(svc, lane_id)
    if svc.anpr is None:
        raise HTTPException(503, {"reason": "NO_ANPR_MODELS"})
    detector, ocr = svc.anpr
    img = face_api._decode(await photo.read())
    loop = asyncio.get_running_loop()
    r = await loop.run_in_executor(None, read_frame, img, detector, ocr, svc.cfg.anpr)
    if r is None:
        raise HTTPException(422, {"reason": "NO_PLATE_IN_PHOTO"})
    async with svc.sessions() as s:
        vehicle = _ref(await repo.vehicle_by_plate_key(s, r.plate.key, blocked=True), svc)

    def check(m: LaneIn) -> None:
        if m.state is not State.IDLE and not m._identifying():
            raise HTTPException(409, {"reason": "NOT_IDENTIFYING"})

    await lane.act(lambda m, now: m.arrive(now) + m.plate(now, r.plate.display, vehicle), check)
    read = PlateReadOut(conf=r.conf, raw_text=r.raw_text)
    return PlatePhotoOut(**_out(lane).model_dump(), plate_read=read)


@router.post("/{lane_id}/checklist")
async def checklist(lane_id: str, body: ChecklistIn, svc: Svc) -> LaneOut:
    lane = _lane(svc, lane_id)

    async def save() -> None:
        async with svc.sessions() as s, s.begin():
            s.add(
                Checklist(
                    attempt_id=lane.attempt_id,
                    apd_ok=body.apd_ok,
                    seal_ok=body.seal_ok,
                    qty_ok=body.qty_ok,
                    notes=body.notes,
                )
            )

    await lane.act(
        lambda m, now: m.checklist(
            now, apd_ok=body.apd_ok, seal_ok=body.seal_ok, qty_ok=body.qty_ok
        ),
        _require(State.CHECKLIST, "NOT_AT_CHECKLIST"),
        save,
    )
    return _out(lane)


@router.post("/{lane_id}/override")
async def override(lane_id: str, body: OverrideIn, svc: Svc) -> LaneOut:
    """The gate keeper's answer to a HOLD, with the reason (SPEC-EDGE §4.1)."""
    lane = _lane(svc, lane_id)

    def check(m: LaneIn) -> None:
        _require(State.HOLD, "NOT_IN_HOLD")(m)
        if body.action == "allow" and m.resume is None:
            raise HTTPException(409, {"reason": "NOTHING_TO_ALLOW"})  # an unknown vehicle

    async def save() -> None:
        _, lane_row = await lane.db_ids()
        code = lane.machine.hold
        async with svc.sessions() as s, s.begin():
            s.add(
                Override(
                    attempt_id=lane.attempt_id,
                    hold_code=code,
                    action=body.action.upper(),
                    reason=body.reason,
                )
            )
            s.add(
                GateEvent(
                    attempt_id=lane.attempt_id,
                    lane_id=lane_row,
                    type="OVERRIDE",
                    payload={"hold": code, "action": body.action, "reason": body.reason},
                    ts=_now(),
                )
            )

    await lane.act(lambda m, now: m.override(now, body.action, body.reason), check, save)
    return _out(lane)


@router.post("/{lane_id}/retry-face")
async def retry_face(lane_id: str, svc: Svc) -> LaneOut:
    lane = _lane(svc, lane_id)

    def check(m: LaneIn) -> None:
        if m.state is not State.HOLD or m.hold not in FACE_HOLDS:
            raise HTTPException(409, {"reason": "NOT_A_FACE_HOLD"})

    await lane.act(lambda m, now: m.retry_face(now), check)
    return _out(lane)


@router.post("/{lane_id}/leave")
async def leave(lane_id: str, svc: Svc) -> LaneOut:
    """The loop is clear again: the vehicle passed, or backed out (simulated)."""
    lane = _lane(svc, lane_id)
    await lane.act(lambda m, now: m.leave(now))
    return _out(lane)


@router.post("/{lane_id}/exit-qty")
async def exit_qty(lane_id: str, body: ExitQtyIn, svc: Svc) -> LaneOut:
    """Lane OUT: the agent truck's filled cylinders (against its LO), or the skid tank's kg
    received (OQ #14), for the Good Issue / Good Received."""
    lane = _lane(svc, lane_id)

    def check(m: LaneIn) -> None:
        _exit(m)
        _require(State.EXIT_CHECK, "NOT_AT_EXIT_CHECK")(m)
        if m.flow == "DISPATCH" and body.qty is None:
            raise HTTPException(422, {"reason": "QTY_REQUIRED"})

    await lane.act(lambda m, now: _exit(m).exit(now, body.qty), check)
    return _out(lane)


@router.post("/{lane_id}/recheck")
async def recheck(lane_id: str, svc: Svc) -> LaneOut:
    """Lane OUT: look at the visit again, once the unloading readings or the QC are recorded;
    after QTY_MISMATCH, count again."""
    lane = _lane(svc, lane_id)

    def check(m: LaneIn) -> None:
        if m.state is not State.HOLD or m.hold not in lane_out.RECHECKS:
            raise HTTPException(409, {"reason": "NOT_A_VISIT_HOLD"})

    await lane.act(lambda m, now: _exit(m).recheck(now), check)
    return _out(lane)

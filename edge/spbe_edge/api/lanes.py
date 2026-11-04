"""The gate lanes for the tablet (SPEC-EDGE §4, §7). A LaneService per lane IN runs the state
machine (orchestrator/lane_in.py) and carries out its effects: the DB lookups, the plate read and
the face check on the lane's cameras, the visit, and the logbook (gate_events).

Until the device drivers exist (M2/M7), the tablet reports the loop (arrive/leave), the RFID tag
(a desk reader or typed) and, if the ANPR misses, the plate; the barrier is simulated. Timeouts
come due as the tablet polls the lane."""

import asyncio
import logging
import time
import uuid
from collections.abc import Awaitable, Callable, Coroutine
from datetime import UTC, datetime
from typing import Any, Literal, cast

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import update

from spbe_edge.api import face as face_api
from spbe_edge.api.deps import Services, Svc
from spbe_edge.api.vehicles import _epc
from spbe_edge.config import LaneConfig
from spbe_edge.db import repo
from spbe_edge.db.models import (
    Attempt,
    Checklist,
    Document,
    GateEvent,
    Override,
    Vehicle,
    Visit,
)
from spbe_edge.orchestrator.lane_in import (
    FACE_HOLDS,
    CheckFace,
    CrewRef,
    DocRef,
    Effect,
    EndAttempt,
    LaneIn,
    LoadDocuments,
    OpenGate,
    Rules,
    State,
    Transition,
    VehicleRef,
)
from spbe_edge.vision.anpr.pipeline import read_plate
from spbe_edge.vision.anpr.plate_rules import normalize
from spbe_edge.vision.face.verifier import verify

router = APIRouter(prefix="/lanes")
log = logging.getLogger(__name__)
Event = Callable[[LaneIn, datetime], list[Effect]]


def _now() -> datetime:
    return datetime.now(UTC)


def _ref(v: Vehicle | None) -> VehicleRef | None:
    return VehicleRef(v.id, v.plate_display, v.type) if v else None


class LaneService:
    def __init__(self, svc: Services, lane: LaneConfig) -> None:
        t = svc.cfg.timeouts
        rules = Rules(svc.cfg.site.enforcement, lane.face_required, t.identify_s, t.checklist_s)
        self.svc, self.lane, self.machine = svc, lane, LaneIn(rules)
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
        crew = next((CrewRef(c.id, c.code, c.name) for c in crews if str(c.id) == r.crew_id), None)
        return r.reason, crew, r.score, r.live_score

    async def _read_plate(self, attempt: uuid.UUID | None) -> None:
        assert self.svc.anpr is not None
        detector, ocr = self.svc.anpr
        camera = self.svc.cameras.get(self.lane.anpr_camera)
        r = await read_plate(camera, detector, ocr, self.svc.cfg.anpr)
        if r is None:
            return  # no plate in view: the tag decides, flagged ANPR_MISS
        async with self.svc.sessions() as s:
            vehicle = _ref(await repo.vehicle_by_plate_key(s, r.key))
        async with self._lock:
            if self.attempt_id == attempt:
                await self._apply(self.machine.plate(_now(), r.plate, vehicle))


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


class RfidIn(BaseModel):
    epc: str


class PlateIn(BaseModel):
    plate: str


class ChecklistIn(BaseModel):
    apd_ok: bool
    seal_ok: bool | None = None  # skid tank
    qty_ok: bool | None = None  # agent truck
    notes: str | None = Field(default=None, max_length=500)


class OverrideIn(BaseModel):
    action: Literal["allow", "reject"]
    reason: str = Field(min_length=10, max_length=500)  # says why, for the logbook


def _lane(svc: Services, lane_id: str) -> LaneService:
    found = svc.lanes.get(lane_id)
    if found is None:
        cfg = next((c for c in svc.cfg.lanes if c.id == lane_id and c.direction == "IN"), None)
        if cfg is None:
            raise HTTPException(404, {"reason": "UNKNOWN_LANE"})
        found = svc.lanes[lane_id] = LaneService(svc, cfg)
    return cast(LaneService, found)


def _out(lane: LaneService) -> LaneOut:
    m = lane.machine
    v, d, c, f = m.vehicle, m.document, m.crew, m.face_result
    return LaneOut(
        lane=lane.lane.id,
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
        if c.direction == "IN"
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
        vehicle = _ref(await repo.vehicle_by_epc(s, epc))
    await lane.act(lambda m, now: m.rfid(now, epc, vehicle))
    return _out(lane)


@router.post("/{lane_id}/plate")
async def plate(lane_id: str, body: PlateIn, svc: Svc) -> LaneOut:
    """A plate typed by the gate keeper (the ANPR's own reads arrive by themselves)."""
    lane = _lane(svc, lane_id)
    if (p := normalize(body.plate)) is None:
        raise HTTPException(422, {"reason": "BAD_PLATE"})
    async with svc.sessions() as s:
        vehicle = _ref(await repo.vehicle_by_plate_key(s, p.key))
    await lane.act(lambda m, now: m.plate(now, p.display, vehicle))
    return _out(lane)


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

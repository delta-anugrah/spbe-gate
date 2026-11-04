"""What happens to a vehicle inside (SPEC-EDGE §4.2, §7), recorded on the tablet's Proses page: the
skid tank's unloading readings (START and END), the agent truck's QC sampling with the agent's
signature. Lane OUT lets neither go without them. And the logbook: every pass through a gate with
its steps (gate_events), in place of the manual one."""

import asyncio
import base64
import binascii
import uuid
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from typing import Any, Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from spbe_edge.api.deps import Services, Svc
from spbe_edge.api.lanes import _now
from spbe_edge.db.models import (
    Attempt,
    Company,
    Crew,
    Document,
    GateEvent,
    Lane,
    QcSampling,
    Transaction,
    UnloadingParam,
    Vehicle,
    Visit,
)

router = APIRouter()
PNG_URL = "data:image/png;base64,"
SIGNATURE_MAX = 200_000  # bytes of PNG; a signature pad's is ~10-30 kB


class Sample(BaseModel):
    weight_kg: float = Field(gt=0, le=100)  # one filled cylinder on the scale
    leak_ok: bool


class ReadingIn(BaseModel):
    phase: Literal["START", "END"]
    level_pct: float = Field(ge=0, le=100)
    pressure_kgcm2: float = Field(ge=0, le=50)
    temp_c: float = Field(ge=-20, le=80)


class QcIn(BaseModel):
    samples: list[Sample] = Field(min_length=1, max_length=100)
    agent_rep_name: str = Field(min_length=2, max_length=120)
    signature_png: str = Field(max_length=SIGNATURE_MAX * 2)  # data:image/png;base64,…


class ReadingOut(BaseModel):
    phase: str
    level_pct: float
    pressure_kgcm2: float
    temp_c: float
    ts: datetime


class QcOut(BaseModel):
    samples: list[Sample]
    agent_rep_name: str
    at: datetime


class TransactionOut(BaseModel):
    kind: str  # GR | GI
    qty: float
    uom: str
    qty_document: float | None
    variance: float | None


class VisitOut(BaseModel):
    id: uuid.UUID
    flow: str
    state: str
    plate: str
    vehicle_type: str
    company: str
    document: str | None  # number
    document_qty: float | None
    uom: str | None
    crew: str | None
    gate_in_at: datetime
    gate_out_at: datetime | None
    flags: list[str]
    unloading: list[ReadingOut]
    qc: QcOut | None
    transaction: TransactionOut | None


class AttemptOut(BaseModel):
    id: uuid.UUID
    lane: str
    direction: str
    started_at: datetime
    ended_at: datetime | None
    outcome: str | None
    flags: list[str]
    plate: str | None
    vehicle_type: str | None
    visit: VisitOut | None


class EventOut(BaseModel):
    type: str
    payload: dict[str, Any]
    ts: datetime


def _f(x: Decimal | None) -> float | None:
    return float(x) if x is not None else None


async def _visit_out(s: AsyncSession, v: Visit) -> VisitOut:
    # ponytail: a few queries per visit; fine for a site's day (tens of visits), join if it grows
    vehicle = await s.get(Vehicle, v.vehicle_id)
    assert vehicle is not None
    company = await s.get(Company, vehicle.company_id)
    doc = await s.get(Document, v.document_id) if v.document_id else None
    crew = await s.get(Crew, v.crew_id) if v.crew_id else None
    readings = await s.scalars(
        select(UnloadingParam).where(UnloadingParam.visit_id == v.id).order_by(UnloadingParam.ts)
    )
    qc = await s.scalar(select(QcSampling).where(QcSampling.visit_id == v.id))
    t = await s.scalar(select(Transaction).where(Transaction.visit_id == v.id))
    return VisitOut(
        id=v.id,
        flow=v.flow,
        state=v.state,
        plate=vehicle.plate_display,
        vehicle_type=vehicle.type,
        company=company.name if company else "",
        document=doc.number if doc else None,
        document_qty=_f(doc.qty) if doc else None,
        uom=doc.uom if doc else None,
        crew=crew.name if crew else None,
        gate_in_at=v.gate_in_at,
        gate_out_at=v.gate_out_at,
        flags=list(v.flags),
        unloading=[
            ReadingOut(
                phase=r.phase,
                level_pct=r.level_pct,
                pressure_kgcm2=r.pressure_kgcm2,
                temp_c=r.temp_c,
                ts=r.ts,
            )
            for r in readings
        ],
        qc=QcOut(
            samples=[Sample(**x) for x in qc.samples],
            agent_rep_name=qc.agent_rep_name,
            at=qc.created_at,
        )
        if qc
        else None,
        transaction=TransactionOut(
            kind=t.kind,
            qty=float(t.qty),
            uom=t.uom,
            qty_document=_f(t.qty_document),
            variance=_f(t.variance),
        )
        if t
        else None,
    )


async def _inside(s: AsyncSession, visit_id: uuid.UUID, flow: str) -> Visit:
    """The visit, still in site and of the flow the record belongs to."""
    v = await s.get(Visit, visit_id)
    if v is None or v.deleted_at is not None:
        raise HTTPException(404, {"reason": "UNKNOWN_VISIT"})
    if v.state != "IN_SITE":
        raise HTTPException(409, {"reason": "VISIT_CLOSED"})
    if v.flow != flow:
        raise HTTPException(409, {"reason": "NOT_" + flow})
    return v


def _signature(data_url: str) -> bytes:
    try:
        if not data_url.startswith(PNG_URL):
            raise ValueError
        png = base64.b64decode(data_url[len(PNG_URL) :], validate=True)
    except (ValueError, binascii.Error):
        raise HTTPException(422, {"reason": "BAD_SIGNATURE"}) from None
    if not png.startswith(b"\x89PNG\r\n\x1a\n") or len(png) > SIGNATURE_MAX:
        raise HTTPException(422, {"reason": "BAD_SIGNATURE"})
    return png


async def _save_signature(svc: Services, png: bytes) -> str:
    """The PNG under the data dir; its path relative to it, as signature_ref."""
    ref = f"signatures/{_now():%Y/%m/%d}/{uuid.uuid4()}.png"
    path = svc.data_dir / ref

    def write() -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(png)

    await asyncio.to_thread(write)
    return ref


@router.get("/visits")
async def list_visits(
    svc: Svc,
    state: Literal["IN_SITE", "COMPLETED", "CANCELLED", "ALL"] = "IN_SITE",
    flow: Literal["RECEIVING", "DISPATCH"] | None = None,
) -> list[VisitOut]:
    """Vehicles inside by default, newest first."""
    q = select(Visit).where(Visit.deleted_at.is_(None))
    if state != "ALL":
        q = q.where(Visit.state == state)
    if flow is not None:
        q = q.where(Visit.flow == flow)
    async with svc.sessions() as s:
        visits = await s.scalars(q.order_by(Visit.gate_in_at.desc()).limit(200))
        return [await _visit_out(s, v) for v in visits]


@router.post("/visits/{visit_id}/unloading")
async def record_unloading(visit_id: uuid.UUID, body: ReadingIn, svc: Svc) -> VisitOut:
    """A skid tank's reading before (START) or after (END) unloading, typed from the gauges
    (source MANUAL; ATG in phase 3). Each phase once: the logbook keeps what was entered."""
    async with svc.sessions() as s, s.begin():
        v = await _inside(s, visit_id, "RECEIVING")
        done = set(
            await s.scalars(select(UnloadingParam.phase).where(UnloadingParam.visit_id == v.id))
        )
        if body.phase in done:
            raise HTTPException(409, {"reason": "ALREADY_RECORDED"})
        if body.phase == "END" and "START" not in done:
            raise HTTPException(409, {"reason": "START_FIRST"})
        s.add(UnloadingParam(visit_id=v.id, source="MANUAL", ts=_now(), **body.model_dump()))
        await s.flush()
        return await _visit_out(s, v)


@router.post("/visits/{visit_id}/qc")
async def record_qc(visit_id: uuid.UUID, body: QcIn, svc: Svc) -> VisitOut:
    """An agent truck's QC sampling: weighed cylinders, leak test, the agent's signature."""
    png = _signature(body.signature_png)
    async with svc.sessions() as s, s.begin():
        v = await _inside(s, visit_id, "DISPATCH")
        if await s.scalar(select(QcSampling.id).where(QcSampling.visit_id == v.id)):
            raise HTTPException(409, {"reason": "ALREADY_RECORDED"})
        s.add(
            QcSampling(
                visit_id=v.id,
                samples=[x.model_dump() for x in body.samples],
                agent_rep_name=body.agent_rep_name.strip(),
                signature_ref=await _save_signature(svc, png),
            )
        )
        await s.flush()
        return await _visit_out(s, v)


@router.get("/logbook")
async def logbook(svc: Svc, day: date | None = None) -> list[AttemptOut]:
    """Every pass through the site's gates on `day` (site time, today by default), newest first:
    who, which lane, how it ended, and the visit it opened or closed."""
    tz = ZoneInfo(svc.cfg.site.timezone)
    start = datetime.combine(day or _now().astimezone(tz).date(), time(), tz)
    q = (
        select(Attempt, Lane, Vehicle)
        .join(Lane, Lane.id == Attempt.lane_id)
        .outerjoin(Vehicle, Vehicle.id == Attempt.vehicle_id)
        .where(Attempt.started_at >= start, Attempt.started_at < start + timedelta(days=1))
        .order_by(Attempt.started_at.desc())
    )
    async with svc.sessions() as s:
        out = []
        for a, lane, vehicle in (await s.execute(q)).all():
            visit = await s.scalar(
                select(Visit).where(or_(Visit.in_attempt_id == a.id, Visit.out_attempt_id == a.id))
            )
            out.append(
                AttemptOut(
                    id=a.id,
                    lane=lane.code,
                    direction=lane.direction,
                    started_at=a.started_at,
                    ended_at=a.ended_at,
                    outcome=a.outcome,
                    flags=list(a.flags),
                    plate=vehicle.plate_display if vehicle else None,
                    vehicle_type=vehicle.type if vehicle else None,
                    visit=await _visit_out(s, visit) if visit else None,
                )
            )
        return out


@router.get("/logbook/{attempt_id}")
async def logbook_steps(attempt_id: uuid.UUID, svc: Svc) -> list[EventOut]:
    """One pass's steps, in order: state changes, barrier, overrides."""
    async with svc.sessions() as s:
        events = await s.scalars(
            select(GateEvent).where(GateEvent.attempt_id == attempt_id).order_by(GateEvent.ts)
        )
        return [EventOut(type=e.type, payload=e.payload, ts=e.ts) for e in events]

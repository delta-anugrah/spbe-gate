"""SPA/LO (and DO/SPP/BPPK) documents for the tablet (SPEC-DATA documents). Edge-local until
documents come from central and the ERP (sync). Checked the way the gate matches them
(repo.active_documents): an SPA is one skid tank's, an LO is an agent's, for any of its trucks."""

import uuid
from collections.abc import Sequence
from datetime import datetime
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, HTTPException, status
from pydantic import AwareDatetime, BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from spbe_edge.api.deps import Svc
from spbe_edge.db import repo
from spbe_edge.db.models import Company, Document, Vehicle
from spbe_edge.vision.anpr.plate_rules import normalize

router = APIRouter(prefix="/documents")
Product = Literal["LPG_BULK", "LPG_3KG", "LPG_5_5KG", "LPG_12KG", "LPG_50KG"]


class DocumentOut(BaseModel):
    id: uuid.UUID
    type: str
    number: str
    company_code: str
    company_name: str
    vehicle_plate: str | None
    qty: float
    uom: str  # KG (bulk LPG) | CYL (cylinders)
    product: str
    valid_from: datetime
    valid_to: datetime
    status: str  # OPEN | IN_USE | CONSUMED | CANCELLED


class DocumentIn(BaseModel):
    type: Literal["SPA", "LO", "DO", "SPP", "BPPK"]
    number: str = Field(min_length=1, max_length=50)
    company_code: str | None = None  # an SPA's company is its skid tank's
    vehicle_plate: str | None = None  # an SPA's skid tank; optional for the others
    qty: Decimal = Field(gt=0)  # kg for bulk LPG, cylinders otherwise
    product: Product
    valid_from: AwareDatetime
    valid_to: AwareDatetime


async def _documents(s: AsyncSession, ids: Sequence[uuid.UUID] | None = None) -> list[DocumentOut]:
    q = (
        select(Document, Company, Vehicle.plate_display)
        .join(Company, Company.id == Document.company_id)
        .outerjoin(Vehicle, Vehicle.id == Document.vehicle_id)
        .where(Document.deleted_at.is_(None))
        .order_by(Document.valid_from.desc(), Document.number)
    )
    if ids is not None:
        q = q.where(Document.id.in_(ids))
    return [
        DocumentOut(
            id=d.id,
            type=d.type,
            number=d.number,
            company_code=c.code,
            company_name=c.name,
            vehicle_plate=plate,
            qty=float(d.qty),
            uom=d.uom,
            product=d.product,
            valid_from=d.valid_from,
            valid_to=d.valid_to,
            status=d.status,
        )
        for d, c, plate in (await s.execute(q)).all()
    ]


async def _vehicle(s: AsyncSession, raw_plate: str) -> Vehicle:
    plate = normalize(raw_plate)
    vehicle = await repo.vehicle_by_plate_key(s, plate.key) if plate else None
    if vehicle is None:
        raise HTTPException(422, {"reason": "UNKNOWN_VEHICLE"})
    return vehicle


@router.get("")
async def list_documents(svc: Svc) -> list[DocumentOut]:
    async with svc.sessions() as s:
        return await _documents(s)


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_document(body: DocumentIn, svc: Svc) -> DocumentOut:
    if body.valid_to <= body.valid_from:
        raise HTTPException(422, {"reason": "BAD_VALIDITY"})
    bulk = body.product == "LPG_BULK"
    if (body.type == "SPA" and not bulk) or (body.type == "LO" and bulk):
        raise HTTPException(422, {"reason": "PRODUCT_MISMATCH"})  # SPA: bulk LPG; LO: cylinders
    number = body.number.strip().upper()  # as printed on the document
    async with svc.sessions() as s, s.begin():
        vehicle = await _vehicle(s, body.vehicle_plate) if body.vehicle_plate else None
        if body.type == "SPA":
            if vehicle is None or vehicle.type != "SKID_TANK":
                raise HTTPException(422, {"reason": "SPA_NEEDS_SKID_TANK"})
            company_id = vehicle.company_id
        else:
            company = await s.scalar(
                select(Company).where(
                    Company.code == body.company_code, Company.deleted_at.is_(None)
                )
            )
            if company is None:
                raise HTTPException(422, {"reason": "UNKNOWN_COMPANY"})
            if body.type == "LO" and company.kind != "AGENT":
                raise HTTPException(422, {"reason": "LO_NEEDS_AGENT"})
            if vehicle is not None and vehicle.company_id != company.id:
                raise HTTPException(422, {"reason": "VEHICLE_COMPANY_MISMATCH"})
            company_id = company.id
        taken = select(Document.id).where(Document.type == body.type, Document.number == number)
        if await s.scalar(taken) is not None:
            raise HTTPException(409, {"reason": "DOCUMENT_TAKEN"})
        site = await repo.site_by_code(s, svc.cfg.site.code)
        if site is None:  # the site's master data has not arrived yet
            raise HTTPException(503, {"reason": "NO_SITE"})
        doc = Document(
            type=body.type,
            number=number,
            site_id=site.id,
            company_id=company_id,
            vehicle_id=vehicle.id if vehicle else None,
            qty=body.qty,
            uom="KG" if bulk else "CYL",
            product=body.product,
            valid_from=body.valid_from,
            valid_to=body.valid_to,
        )
        s.add(doc)
        await s.flush()
        doc_id = doc.id
    async with svc.sessions() as s:
        return (await _documents(s, [doc_id]))[0]


@router.post("/{document_id}/cancel")
async def cancel_document(document_id: uuid.UUID, svc: Svc) -> DocumentOut:
    """An OPEN document taken back (entered wrong, order cancelled): the gate no longer accepts
    it. One already used at the gate stays as it is."""
    async with svc.sessions() as s, s.begin():
        doc = await s.get(Document, document_id, with_for_update=True)
        if doc is None or doc.deleted_at is not None:
            raise HTTPException(404, {"reason": "DOCUMENT_NOT_FOUND"})
        if doc.status != "OPEN":
            raise HTTPException(409, {"reason": "DOCUMENT_NOT_OPEN"})
        doc.status = "CANCELLED"
    async with svc.sessions() as s:
        return (await _documents(s, [document_id]))[0]

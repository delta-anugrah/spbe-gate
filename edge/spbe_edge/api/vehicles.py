"""Vehicles and their RFID tags for the tablet (SPEC-DATA vehicles, rfid_tags). Edge-local, like
the crews, until master data comes from central (sync). The plate is stored the way the ANPR reads
it (plate_rules.normalize), so the gate finds the vehicle by its plate and by its tag."""

import re
import uuid
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, HTTPException, Response, status
from pydantic import BaseModel
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from spbe_edge.api.deps import Svc
from spbe_edge.db.models import Company, RfidTag, Vehicle
from spbe_edge.vision.anpr.plate_rules import normalize

router = APIRouter(prefix="/vehicles")
COMPANY_KIND = {"SKID_TANK": "TRANSPORTER", "AGENT_TRUCK": "AGENT"}
EPC = re.compile(r"[0-9A-F]{8,64}")  # hex; a Gen2 tag's EPC is usually 96 bits, 24 characters


class TagOut(BaseModel):
    epc: str
    status: str  # ACTIVE | LOST | REVOKED


class VehicleOut(BaseModel):
    id: uuid.UUID
    plate: str
    plate_key: str
    type: str
    company_code: str
    company_name: str
    status: str
    tags: list[TagOut]  # the ACTIVE one first


class VehicleIn(BaseModel):
    plate: str
    type: Literal["SKID_TANK", "AGENT_TRUCK"]
    company_code: str
    epc: str | None = None  # its RFID tag; can also be set later


class TagIn(BaseModel):
    epc: str


def _epc(raw: str) -> str:
    epc = re.sub(r"[\s:-]", "", raw).upper()  # as a reader or a label prints it
    if not EPC.fullmatch(epc):
        raise HTTPException(422, {"reason": "BAD_EPC"})
    return epc


async def _vehicles(s: AsyncSession, ids: Sequence[uuid.UUID] | None = None) -> list[VehicleOut]:
    q = (
        select(Vehicle, Company)
        .join(Company, Company.id == Vehicle.company_id)
        .where(Vehicle.deleted_at.is_(None))
        .order_by(Vehicle.plate_key)
    )
    if ids is not None:
        q = q.where(Vehicle.id.in_(ids))
    rows = (await s.execute(q)).all()
    tags: dict[uuid.UUID, list[TagOut]] = {}
    for t in await s.scalars(
        select(RfidTag)
        .where(RfidTag.vehicle_id.in_([v.id for v, _ in rows]), RfidTag.deleted_at.is_(None))
        .order_by(RfidTag.status, RfidTag.issued_at.desc().nulls_last())  # ACTIVE sorts first
    ):
        tags.setdefault(t.vehicle_id, []).append(TagOut(epc=t.epc, status=t.status))
    return [
        VehicleOut(
            id=v.id,
            plate=v.plate_display,
            plate_key=v.plate_key,
            type=v.type,
            company_code=c.code,
            company_name=c.name,
            status=v.status,
            tags=tags.get(v.id, []),
        )
        for v, c in rows
    ]


async def _vehicle(s: AsyncSession, vehicle_id: uuid.UUID) -> Vehicle:
    vehicle = await s.get(Vehicle, vehicle_id, with_for_update=True)
    if vehicle is None or vehicle.deleted_at is not None:
        raise HTTPException(404, {"reason": "VEHICLE_NOT_FOUND"})
    return vehicle


async def _attach(s: AsyncSession, vehicle_id: uuid.UUID, epc: str) -> None:
    """Make epc the vehicle's one ACTIVE tag, revoking the others. A tag row used before (revoked,
    lost, a deleted vehicle's) is taken over: epc is unique."""
    tag = await s.scalar(select(RfidTag).where(RfidTag.epc == epc).with_for_update())
    if tag is not None and tag.vehicle_id != vehicle_id and tag.status == "ACTIVE":
        owner = await s.get(Vehicle, tag.vehicle_id)
        if tag.deleted_at is None and owner is not None and owner.deleted_at is None:
            raise HTTPException(409, {"reason": "EPC_TAKEN", "plate": owner.plate_display})
    await s.execute(
        update(RfidTag)
        .where(RfidTag.vehicle_id == vehicle_id, RfidTag.status == "ACTIVE", RfidTag.epc != epc)
        .values(status="REVOKED")
    )
    if tag is None:
        s.add(RfidTag(epc=epc, vehicle_id=vehicle_id, status="ACTIVE", issued_at=datetime.now(UTC)))
    elif (tag.vehicle_id, tag.status, tag.deleted_at) != (vehicle_id, "ACTIVE", None):
        tag.vehicle_id, tag.status, tag.deleted_at = vehicle_id, "ACTIVE", None
        tag.issued_at = datetime.now(UTC)


@router.get("")
async def list_vehicles(svc: Svc) -> list[VehicleOut]:
    async with svc.sessions() as s:
        return await _vehicles(s)


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_vehicle(body: VehicleIn, svc: Svc) -> VehicleOut:
    if (plate := normalize(body.plate)) is None:
        raise HTTPException(422, {"reason": "BAD_PLATE"})
    epc = _epc(body.epc) if body.epc else None
    async with svc.sessions() as s, s.begin():
        company = await s.scalar(
            select(Company).where(Company.code == body.company_code, Company.deleted_at.is_(None))
        )
        if company is None or company.kind != COMPANY_KIND[body.type]:
            raise HTTPException(422, {"reason": "COMPANY_TYPE_MISMATCH"})
        vehicle = await s.scalar(
            select(Vehicle).where(Vehicle.plate_key == plate.key).with_for_update()
        )
        if vehicle is None:
            vehicle = Vehicle(
                plate_display=plate.display,
                plate_key=plate.key,
                type=body.type,
                company_id=company.id,
            )
            s.add(vehicle)
            await s.flush()  # its id, for the tag
        elif vehicle.deleted_at is None:
            raise HTTPException(409, {"reason": "PLATE_TAKEN"})
        else:  # deleted before: the same plate is the same vehicle, registered again
            vehicle.plate_display, vehicle.type, vehicle.company_id = (
                plate.display,
                body.type,
                company.id,
            )
            vehicle.status, vehicle.deleted_at = "ACTIVE", None
        if epc is not None:
            await _attach(s, vehicle.id, epc)
        vehicle_id = vehicle.id
    async with svc.sessions() as s:
        return (await _vehicles(s, [vehicle_id]))[0]


@router.put("/{vehicle_id}/tag")
async def set_tag(vehicle_id: uuid.UUID, body: TagIn, svc: Svc) -> VehicleOut:
    """The vehicle's RFID tag: a first one, or a new one for a lost tag. The old tag is revoked: it
    no longer opens the gate."""
    epc = _epc(body.epc)
    async with svc.sessions() as s, s.begin():
        await _vehicle(s, vehicle_id)
        await _attach(s, vehicle_id, epc)
    async with svc.sessions() as s:
        return (await _vehicles(s, [vehicle_id]))[0]


@router.delete("/{vehicle_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_vehicle(vehicle_id: uuid.UUID, svc: Svc) -> Response:
    """Soft delete: visits keep their vehicle. Its tags are revoked; the plate and the tag can be
    registered again."""
    async with svc.sessions() as s, s.begin():
        (await _vehicle(s, vehicle_id)).deleted_at = datetime.now(UTC)
        await s.execute(
            update(RfidTag)
            .where(RfidTag.vehicle_id == vehicle_id, RfidTag.status == "ACTIVE")
            .values(status="REVOKED")
        )
    return Response(status_code=status.HTTP_204_NO_CONTENT)

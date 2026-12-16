"""A visit's bon: its lines for the tablet's preview, and printing it on the PC SPBE's USB
printer (devices/printer.py). No printer plugged in: 503 NO_PRINTER, the preview still works."""

import asyncio
import uuid
from zoneinfo import ZoneInfo

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from spbe_edge.api.deps import Svc
from spbe_edge.db.models import Company, Document, Site, Vehicle, Visit
from spbe_edge.devices.printer import NoPrinter
from spbe_edge.receipt import Bon, escpos, lines

router = APIRouter(prefix="/receipts")


class ReceiptOut(BaseModel):
    lines: list[str]


async def _lines(svc: Svc, visit_id: uuid.UUID) -> list[str]:
    async with svc.sessions() as s:
        visit = await s.get(Visit, visit_id)
        if visit is None or visit.deleted_at is not None:
            raise HTTPException(404, {"reason": "UNKNOWN_VISIT"})
        vehicle = await s.get(Vehicle, visit.vehicle_id)
        company = await s.get(Company, vehicle.company_id) if vehicle else None
        doc = await s.get(Document, visit.document_id) if visit.document_id else None
        site = await s.get(Site, visit.site_id)
    bon = Bon(
        spbe=site.name if site else svc.cfg.site.code,
        plate=vehicle.plate_display if vehicle else "-",
        company=company.name if company else None,
        document=f"{doc.type} {doc.number}" if doc else None,
        gate_in_at=visit.gate_in_at,
        gate_out_at=visit.gate_out_at,
        gi_number=visit.gi_number,
        cylinders=visit.cylinders_out,
    )
    return lines(bon, ZoneInfo(svc.cfg.site.timezone))


@router.get("/{visit_id}")
async def receipt(visit_id: uuid.UUID, svc: Svc) -> ReceiptOut:
    return ReceiptOut(lines=await _lines(svc, visit_id))


@router.post("/{visit_id}/print")
async def print_receipt(visit_id: uuid.UUID, svc: Svc) -> ReceiptOut:
    """Print the bon; 503 NO_PRINTER when none is plugged in (or it refused the write)."""
    text = await _lines(svc, visit_id)
    try:
        await asyncio.get_running_loop().run_in_executor(None, svc.printer.write, escpos(text))
    except NoPrinter as e:
        raise HTTPException(503, {"reason": "NO_PRINTER"}) from e
    return ReceiptOut(lines=text)

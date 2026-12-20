"""The Palang tab's ESP32 traffic: what the edge sent the relay board and what it answered, and the
inbox a developer switches on to see what the board sends the PC (devices/esp32_traffic.py)."""

import logging
import uuid
from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel

from spbe_edge.api.deps import Services, Svc
from spbe_edge.devices.esp32_traffic import Traffic
from spbe_edge.devices.fault import fault_code
from spbe_edge.devices.io_esp32 import Esp32HttpRelay

router = APIRouter()
log = logging.getLogger(__name__)


class TrafficEntry(BaseModel):
    ts: datetime
    direction: Literal["out", "in"]
    text: str
    answer: str | None
    ok: bool
    source: str | None


class Esp32Traffic(BaseModel):
    available: bool  # an esp32_http relay runs on this edge
    entries: list[TrafficEntry]  # newest first
    inbox_active: bool
    inbox_until: datetime | None  # UTC
    inbox_url: str


class InboxSet(BaseModel):
    on: bool


@router.get("/io/esp32-traffic")
async def esp32_traffic(svc: Svc) -> Esp32Traffic:
    return _traffic(svc)


@router.post("/io/esp32-traffic/inbox")
async def set_inbox(
    body: InboxSet, svc: Svc, x_staff_id: Annotated[uuid.UUID | None, Header()] = None
) -> Esp32Traffic:
    """Listen (or renew) for what the board sends, or stop."""
    if not body.on:
        await svc.esp32_inbox.stop()
        return _traffic(svc)
    relay = _relay(svc)
    if relay is None:
        raise HTTPException(409, {"reason": "NO_ESP32"})
    try:
        await svc.esp32_inbox.start(relay.traffic, relay.key)
    except OSError as e:  # no hotspot on this PC, or the port is taken
        log.exception("esp32 inbox could not listen")
        raise HTTPException(502, {"reason": "ESP32_ACCESS_FAILED", "fault": fault_code(e)}) from e
    log.warning("esp32 inbox opened from Perangkat (staff %s)", x_staff_id)
    return _traffic(svc)


def _relay(svc: Services) -> Esp32HttpRelay | None:
    return next((m for m in svc.io.values() if isinstance(m, Esp32HttpRelay)), None)


def _traffic(svc: Services) -> Esp32Traffic:
    relay, state = _relay(svc), svc.esp32_inbox.state()
    log_ = relay.traffic if relay is not None else Traffic()
    return Esp32Traffic(
        available=relay is not None,
        entries=[TrafficEntry(**vars(e)) for e in log_.entries()],
        inbox_active=state.active,
        inbox_until=state.until,
        inbox_url=state.url,
    )

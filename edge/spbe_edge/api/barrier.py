"""The barrier relays for the Developer's Perangkat page, tab Palang: each lane's relay and whether
its module answered, and a manual pulse to try one (a technician at the gate, no truck check). A
gate keeper's manual open stays the lane's override, with its reason (api/lanes.py)."""

import logging
import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Header, HTTPException, status
from pydantic import BaseModel

from spbe_edge.api.deps import Svc
from spbe_edge.devices.io_esp32 import Esp32HttpRelay

router = APIRouter()
log = logging.getLogger(__name__)


class BarrierRelay(BaseModel):
    lane: str
    module: str
    driver: Literal["modbus_tcp", "usb_hid", "esp32_http", "sim"]
    coil: int
    ok: bool | None  # the module's last command or read answered; None: sim, nothing to try
    relays: str | None = None  # esp32_http: its 4 relays as it just answered, "1000" = 1 on


@router.get("/io/barriers")
async def barriers(svc: Svc) -> list[BarrierRelay]:
    drivers = {m.id: m.driver for m in svc.cfg.devices.io_modules}
    out = []
    for lane in svc.cfg.lanes:
        module = svc.io.get(lane.io.module)
        relays = await module.status() if isinstance(module, Esp32HttpRelay) else None
        out.append(
            BarrierRelay(
                lane=lane.id,
                module=lane.io.module,
                driver=drivers[lane.io.module],
                coil=lane.io.barrier_coil,
                ok=None if module is None else module.ok,
                relays=relays,
            )
        )
    return out


@router.post("/io/barriers/{lane_id}/open", status_code=status.HTTP_204_NO_CONTENT)
async def open_barrier(
    lane_id: str, svc: Svc, x_staff_id: Annotated[uuid.UUID | None, Header()] = None
) -> None:
    """Pulse the lane's barrier relay for timeouts.barrier_pulse_ms, as a press of its button."""
    lane = next((ln for ln in svc.cfg.lanes if ln.id == lane_id), None)
    if lane is None:
        raise HTTPException(404, {"reason": "NO_LANE"})
    module = svc.io.get(lane.io.module)
    if module is None:
        raise HTTPException(409, {"reason": "NO_RELAY"})  # a sim module: no relay to click
    log.warning("lane %s: barrier opened by hand from Perangkat (staff %s)", lane.id, x_staff_id)
    try:
        await module.pulse(lane.io.barrier_coil, svc.cfg.timeouts.barrier_pulse_ms)
    except Exception as e:  # the technician needs the reason, the log keeps the traceback
        log.exception("lane %s: manual barrier pulse failed", lane.id)
        raise HTTPException(502, {"reason": "RELAY_FAILED", "error": str(e)[:200]}) from e

"""The barrier relays for the Developer's Perangkat page, tab Palang: each lane's relay and whether
its module answered, and a manual pulse to try one (a technician at the gate, no truck check). A
gate keeper's manual open stays the lane's override, with its reason (api/lanes.py)."""

import asyncio
import logging
import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Header, HTTPException, status
from pydantic import BaseModel

from spbe_edge.api.deps import Svc
from spbe_edge.devices.fault import fault_code
from spbe_edge.devices.io_esp32 import Esp32HttpRelay
from spbe_edge.topics import Barriers, chosen_coils

router = APIRouter()
log = logging.getLogger(__name__)


class BarrierRelay(BaseModel):
    lane: str
    module: str
    driver: Literal["modbus_tcp", "usb_hid", "esp32_http", "sim"]
    coils: list[int]  # [left, right], or one coil
    close_coils: list[int]  # the lowering relays, [left, right]; empty: none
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
                coils=lane.io.barrier_coils,
                close_coils=lane.io.close_coils,
                ok=None if module is None else module.ok,
                relays=relays,
            )
        )
    return out


@router.post("/io/barriers/{lane_id}/open", status_code=status.HTTP_204_NO_CONTENT)
async def open_barrier(
    lane_id: str,
    svc: Svc,
    which: Barriers = "both",
    x_staff_id: Annotated[uuid.UUID | None, Header()] = None,
) -> None:
    """Pulse the lane's chosen barrier relays for timeouts.barrier_pulse_ms, as a button press."""
    await _press(svc, lane_id, which, x_staff_id, close=False)


@router.post("/io/barriers/{lane_id}/close", status_code=status.HTTP_204_NO_CONTENT)
async def close_barrier(
    lane_id: str,
    svc: Svc,
    which: Barriers = "both",
    x_staff_id: Annotated[uuid.UUID | None, Header()] = None,
) -> None:
    """Pulse the lane's chosen lowering relays (close_coils), as a button press. No loop check:
    the technician stands at the barrier."""
    await _press(svc, lane_id, which, x_staff_id, close=True)


async def _press(
    svc: Svc, lane_id: str, which: Barriers, staff: uuid.UUID | None, *, close: bool
) -> None:
    lane = next((ln for ln in svc.cfg.lanes if ln.id == lane_id), None)
    if lane is None:
        raise HTTPException(404, {"reason": "NO_LANE"})
    module = svc.io.get(lane.io.module)
    if module is None:
        raise HTTPException(409, {"reason": "NO_RELAY"})  # a sim module: no relay to click
    if which == "right" and len(lane.io.barrier_coils) == 1:
        raise HTTPException(409, {"reason": "NO_SUCH_BARRIER"})
    if close and not lane.io.close_coils:
        raise HTTPException(409, {"reason": "NO_CLOSE_RELAY"})  # it closes by itself
    coils = lane.io.close_coils if close else lane.io.barrier_coils
    verb = "closed" if close else "opened"
    log.warning(
        "lane %s: barrier %s %s by hand from Perangkat (staff %s)", lane.id, which, verb, staff
    )
    ms = svc.cfg.timeouts.barrier_pulse_ms
    try:
        await asyncio.gather(*(module.pulse(c, ms) for c in chosen_coils(coils, which)))
    except Exception as e:  # the page gets a code only, the log keeps the exception and traceback
        log.exception("lane %s: manual barrier pulse failed", lane.id)
        raise HTTPException(502, {"reason": "RELAY_FAILED", "fault": fault_code(e)}) from e

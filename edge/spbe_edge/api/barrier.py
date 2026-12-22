"""The barrier relays for the Developer's Perangkat page, tab Palang: each lane's relay and whether
its module answered, and a manual raise or lowering to try one; and the gate keeper's Palang
Darurat (emergency), which also holds the portal up. Both move the barriers through the lane's
LaneIo, so a lowering is refused onto an occupied loop (hard rule 3), and each press is a
gate_events BARRIER row. A gate keeper's manual open of a held pass stays the lane's override,
with its reason (api/lanes.py)."""

import logging
import uuid
from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Header, HTTPException, status
from pydantic import BaseModel, Field, StringConstraints, ValidationError
from sqlalchemy import func
from sqlalchemy.dialects.postgresql import insert

from spbe_edge.api import lanes
from spbe_edge.api.deps import Services, Svc
from spbe_edge.config import IoBinding, IoModuleConfig, Settings
from spbe_edge.db import repo
from spbe_edge.db.models import BarrierRelays, GateEvent
from spbe_edge.devices.fault import fault_code
from spbe_edge.devices.io import LaneIo, link_portals
from spbe_edge.devices.io_esp32 import Esp32HttpRelay
from spbe_edge.devices.relays import rewired, with_saved
from spbe_edge.text import REASON_MIN, aman
from spbe_edge.topics import Barriers, chosen_coils

router = APIRouter()
log = logging.getLogger(__name__)


class Emergency(BaseModel):
    held: bool  # Palang Darurat holds the portal up: no automatic close
    since: datetime | None  # UTC


class BarrierRelay(BaseModel):
    lane: str
    module: str
    driver: Literal["modbus_tcp", "usb_hid", "esp32_http", "sim"]
    coils: list[int]  # [left, right], or one coil
    close_coils: list[int]  # the lowering relays, [left, right]; empty: none
    ok: bool | None  # the module's last command or read answered; None: sim, nothing to try
    relays: str | None = None  # esp32_http: its 4 relays as it just answered, "1000" = 1 on
    emergency: Emergency
    holdable: bool  # Palang Darurat can hold it up: only with lowering relays (close_coils)


@router.get("/io/barriers")
async def barriers(svc: Svc) -> list[BarrierRelay]:
    drivers = {m.id: m.driver for m in svc.cfg.devices.io_modules}
    out = []
    for lane in svc.cfg.lanes:
        module = svc.io.get(lane.io.module)
        relays = await module.status() if isinstance(module, Esp32HttpRelay) else None
        io = svc.lane_io.get(lane.id)
        since = io.emergency() if io else None
        out.append(
            BarrierRelay(
                lane=lane.id,
                module=lane.io.module,
                driver=drivers[lane.io.module],
                coils=lane.io.barrier_coils,
                close_coils=lane.io.close_coils,
                ok=None if module is None else module.ok,
                relays=relays,
                emergency=Emergency(held=since is not None, since=since),
                holdable=bool(lane.io.close_coils),
            )
        )
    return out


class LoopView(BaseModel):
    lane: str
    module: str
    loop_input: int
    sensor: bool  # the lane reads a loop detector; False: the tablet's Tiba/Selesai is its loop
    state: Literal["occupied", "clear"] | None  # as the gate uses it, debounced; None: unread
    unreadable: bool  # the module's last loop read failed
    since: datetime | None  # UTC, when the state last changed


@router.get("/io/loops")
async def loops(svc: Svc) -> list[LoopView]:
    """Perangkat's tab Loop: each lane's loop detector as the gate sees it, read only."""
    out = []
    for lane in svc.cfg.lanes:
        io = svc.lane_io.get(lane.id)
        watched, occupied, unreadable, since = io.loop_view() if io else (False, None, False, None)
        state = None if occupied is None else ("occupied" if occupied else "clear")
        out.append(
            LoopView(
                lane=lane.id,
                module=lane.io.module,
                loop_input=lane.io.loop_input,
                sensor=watched,
                state=state if watched else None,
                unreadable=unreadable and watched,
                since=since if watched else None,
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
    """Raise the lane's chosen barriers (LaneIo.open), as a button press."""
    await _press(svc, lane_id, which, x_staff_id, "open")


@router.post("/io/barriers/{lane_id}/close", status_code=status.HTTP_204_NO_CONTENT)
async def close_barrier(
    lane_id: str,
    svc: Svc,
    which: Barriers = "both",
    confirm_no_loop: bool = False,
    x_staff_id: Annotated[uuid.UUID | None, Header()] = None,
) -> None:
    """Lower the lane's chosen barriers (LaneIo.close, its lowering relays): refused, 409 with
    the reason, onto an occupied, settling or unreadable loop, or while the portal's other lane
    uses it (hard rule 3); on a portal with a lane that reads no loop, unless confirmed."""
    await _press(svc, lane_id, which, x_staff_id, "close", confirm_no_loop=confirm_no_loop)


Action = Literal["open", "close", "end_hold"]


class EmergencyIn(BaseModel):
    action: Action
    which: Barriers = "both"
    # says why, for the logbook; spaces alone are no reason
    reason: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=REASON_MIN, max_length=500)
    ]
    confirm_no_loop: bool = False  # a close on a portal with a lane that reads no loop


@router.post("/io/barriers/{lane_id}/emergency", status_code=status.HTTP_204_NO_CONTENT)
async def emergency(
    lane_id: str,
    body: EmergencyIn,
    svc: Svc,
    x_staff_id: Annotated[uuid.UUID | None, Header()] = None,
) -> None:
    """Palang Darurat, the gate keeper's (design 2026-12-22): open raises the barriers and holds
    the portal up (the orchestrator's automatic close is skipped; only with lowering relays,
    else the barrier drops by itself once the loop clears); close lowers them as Perangkat's
    does and ends the hold once all of the portal's barriers are down; end_hold ends it without
    moving anything. Always by a named gate keeper (X-Staff-Id, set by the web)."""
    if x_staff_id is None:
        raise HTTPException(422, {"reason": "NO_STAFF"})
    if not aman(body.reason):
        raise HTTPException(422, {"reason": "UNSAFE_TEXT"})
    await _press(
        svc,
        lane_id,
        body.which,
        x_staff_id,
        body.action,
        body.reason,
        confirm_no_loop=body.confirm_no_loop,
    )


VERB = {"open": "opened", "close": "closed", "end_hold": "emergency hold ended"}


async def _press(
    svc: Svc,
    lane_id: str,
    which: Barriers,
    staff: uuid.UUID | None,
    action: Action,
    reason: str | None = None,  # Palang Darurat's; None: Perangkat
    *,
    confirm_no_loop: bool = False,
) -> None:
    lane = next((ln for ln in svc.cfg.lanes if ln.id == lane_id), None)
    if lane is None:
        raise HTTPException(404, {"reason": "NO_LANE"})
    io = svc.lane_io.get(lane.id)
    if svc.io.get(lane.io.module) is None or io is None:
        raise HTTPException(409, {"reason": "NO_RELAY"})  # a sim module: no relay to click
    if action != "end_hold" and which == "right" and len(lane.io.barrier_coils) == 1:
        raise HTTPException(409, {"reason": "NO_SUCH_BARRIER"})
    if action == "close" and not lane.io.close_coils:
        raise HTTPException(409, {"reason": "NO_CLOSE_RELAY"})  # it closes by itself
    if action == "close" and io.blind() and not confirm_no_loop:
        # no loop to read on this portal: only the person pressing can see it is clear
        raise HTTPException(409, {"reason": "NO_LOOP_CONFIRM"})
    source = "PERANGKAT" if reason is None else "EMERGENCY"
    log.warning(
        "lane %s: barrier %s %s by hand from %s (staff %s, reason %r)",
        lane.id,
        which,
        VERB[action],
        source,
        staff,
        reason,
    )
    result = await _move(io, action, which, emergency=reason is not None)
    payload = {"source": source, "action": action, "which": which, "result": result}
    if reason is not None:
        payload["reason"] = reason
    await _record(svc, lane.id, {**payload, "staff_id": str(staff) if staff else None})
    if result == "FAULT":  # the page gets a code only, the log keeps the exception and traceback
        fault = fault_code(io.fault) if io.fault else "FAILED"
        raise HTTPException(502, {"reason": "RELAY_FAILED", "fault": fault})
    if result != "done":
        log.warning("lane %s: barrier %s refused: %s", lane.id, VERB[action], result)
        raise HTTPException(409, {"reason": result})


async def _move(io: LaneIo, action: Action, which: Barriers, *, emergency: bool) -> str:
    """The move through LaneIo: "done", or the refusal code."""
    if action == "end_hold":
        io.end_hold()
        return "done"
    lowers = io.lane.io.close_coils
    if action == "open":
        held_before = io.emergency() is not None
        # with no lowering relay the barrier drops by itself once the loop clears: nothing to hold
        hold = emergency and bool(lowers)
        if hold:
            io.hold()  # before the pulse: a LEFT close arriving meanwhile is skipped
        # only an emergency raise claims the portal; a Perangkat raise leaves the other lane free
        if await io.open(which, claim=hold):
            return "done"
        if hold and not held_before:
            io.end_hold()  # the barrier never went up: no hold of ours to keep
        return "FAULT"
    refused = await io.close(which)
    # the hold ends only once every barrier of the portal is down, not one of two
    if refused is None and emergency and set(chosen_coils(lowers, which)) == set(lowers):
        io.end_hold()
    return refused or "done"


async def _record(svc: Services, lane_id: str, payload: dict[str, str | None]) -> None:
    """The press for the logbook: a gate_events BARRIER row outside any attempt, on the lane's
    current visit if a pass is in hand. Never fails the press: the barrier already moved."""
    ctl = svc.lanes.get(lane_id)
    try:
        async with svc.sessions.begin() as s:
            row = await repo.lane_by_code(s, svc.cfg.site.code, lane_id)
            if row is None:  # master data not here yet
                log.warning("lane %s: barrier press not recorded, no lane row", lane_id)
                return
            event = GateEvent(
                attempt_id=None,
                visit_id=ctl.current_visit if ctl else None,
                lane_id=row.id,
                type="BARRIER",
                payload=payload,
                ts=svc.clock.now(),
            )
            s.add(event)
    except Exception:
        log.exception("lane %s: barrier press not recorded", lane_id)


Relay = Annotated[int, Field(ge=0, le=99)]
# the relay numbers each board prints (devices/io_esp32.py, io_usb.py); modbus counts from 0
RELAY_RANGE = {"esp32_http": (1, 4), "usb_hid": (1, 8)}


class RelaysSet(BaseModel):
    """A portal's relay numbers: raise [left, right] (or [only]); lower the same, or empty for
    none; the same lower relay twice lowers both barriers at once."""

    coils: list[Relay] = Field(min_length=1, max_length=2)
    close_coils: list[Relay] = Field(default=[], max_length=2)


@router.put("/io/barriers/{lane_id}/relays", status_code=status.HTTP_204_NO_CONTENT)
async def set_relays(
    lane_id: str,
    body: RelaysSet,
    svc: Svc,
    x_staff_id: Annotated[uuid.UUID | None, Header()] = None,
) -> None:
    """Change the relay numbers of the lane's portal (every lane sharing it) and keep them over
    config.yaml's. Validated as a whole config, so a clash with another lane is refused."""
    lane = next((ln for ln in svc.cfg.lanes if ln.id == lane_id), None)
    if lane is None:
        raise HTTPException(404, {"reason": "NO_LANE"})
    driver = next(m.driver for m in svc.cfg.devices.io_modules if m.id == lane.io.module)
    lo, hi = RELAY_RANGE.get(driver, (0, 99))
    if not all(lo <= c <= hi for c in [*body.coils, *body.close_coils]):
        raise HTTPException(422, {"reason": "RELAY_OUT_OF_RANGE", "min": lo, "max": hi})
    portal = [ln.id for ln in svc.cfg.lanes if _relays(ln.io) == _relays(lane.io)]  # IN-1 + OUT-1
    try:
        cfg = rewired(svc.cfg, {lane_id: (body.coils, body.close_coils) for lane_id in portal})
    except ValidationError as e:
        log.info("relays for %s refused: %s", lane_id, e.errors(include_url=False))
        raise HTTPException(409, {"reason": "RELAYS_CLASH"}) from e
    async with svc.sessions.begin() as s:
        for lane_id in portal:
            row = {"lane_id": lane_id, "barrier_coils": body.coils, "close_coils": body.close_coils}
            update = {**row, "updated_at": func.now(), "updated_by": x_staff_id}
            q = insert(BarrierRelays).values(**row, updated_by=x_staff_id)
            await s.execute(q.on_conflict_do_update(index_elements=["lane_id"], set_=update))
    _use(svc, cfg)
    log.warning(
        "lane %s: relays set to up %s down %s from Perangkat (staff %s)",
        ", ".join(portal),
        body.coils,
        body.close_coils,
        x_staff_id,
    )


def _relays(io: IoBinding) -> tuple[str, list[int], list[int]]:
    return io.module, io.barrier_coils, io.close_coils


def _use(svc: Services, cfg: Settings) -> None:
    """Swap the running lanes' io bindings in place: the lane objects are shared by the lane's
    controller and LaneIo, which read lane.io at every pulse."""
    new = {ln.id: ln.io for ln in cfg.lanes}
    for lane in svc.cfg.lanes:
        lane.io = new[lane.id]
    link_portals(svc.lane_io.values())
    lanes.link_lanes(svc)


async def apply_saved(svc: Services) -> None:
    """At start, before the lanes: the Palang tab's relay numbers over config.yaml's."""
    cfg = await with_saved(svc.cfg, svc.sessions)
    if cfg is not svc.cfg:
        _use(svc, cfg)


class Esp32Access(BaseModel):
    """The ESP32 bridge (devices/esp32_bridge.py) as the Palang tab shows it."""

    available: bool  # an esp32_http module is in the config
    active: bool
    until: datetime | None  # UTC, when it switches itself off
    url: str  # what the tablet or laptop opens while active
    target: str | None  # the ESP32's own host:port, which the hotspot keeps the tablet from


class Esp32AccessSet(BaseModel):
    on: bool


@router.get("/io/esp32-access")
async def esp32_access(svc: Svc) -> Esp32Access:
    return _access(svc)


@router.post("/io/esp32-access")
async def set_esp32_access(
    body: Esp32AccessSet,
    svc: Svc,
    x_staff_id: Annotated[uuid.UUID | None, Header()] = None,
) -> Esp32Access:
    """Open (or renew) or close the developer's way to the ESP32 from the hotspot."""
    bridge = svc.esp32_bridge
    if not body.on:
        await bridge.stop()
        log.warning("esp32 access closed from Perangkat (staff %s)", x_staff_id)
        return _access(svc)
    target = _esp32(svc)
    if target is None:
        raise HTTPException(409, {"reason": "NO_ESP32"})
    try:
        await bridge.start(target.host, target.port)
    except OSError as e:  # no hotspot on this PC, or the port is taken
        log.exception("esp32 access could not listen")
        raise HTTPException(502, {"reason": "ESP32_ACCESS_FAILED", "fault": fault_code(e)}) from e
    log.warning("esp32 access opened from Perangkat (staff %s)", x_staff_id)
    return _access(svc)


def _esp32(svc: Services) -> IoModuleConfig | None:
    return next((m for m in svc.cfg.devices.io_modules if m.driver == "esp32_http"), None)


def _access(svc: Services) -> Esp32Access:
    s, esp32 = svc.esp32_bridge.state(), _esp32(svc)
    return Esp32Access(
        available=esp32 is not None,
        active=s.active,
        until=s.until,
        url=f"http://{s.listen}/",
        target=None if esp32 is None else f"{esp32.host}:{esp32.port}",
    )

"""Site PC updates (design 2026-12-16, additions 2026-12-20 C): the updater's lane hold, and the
tablet's "Pembaruan aplikasi" card (Developer only).

- `POST /api/v1/maintenance-hold` (agen-lokasi's serah-token as a bearer): the hold on or off,
  its TTL.
- `GET /api/v1/updates`: the updater's status file and the running release.
- `POST /api/v1/updates/checks`: asks the updater to check the cloud now (the request file
  `cek`)."""

import json
import logging
import os
import time
import uuid
from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field, model_validator

from spbe_edge.api.deps import Services, Svc
from spbe_edge.api.lanes import start_lanes
from spbe_edge.db import models as m
from spbe_edge.orchestrator.lane_in import State
from spbe_edge.pemeliharaan import TTL_MAX_S, TTL_S
from spbe_edge.serah import bearer

log = logging.getLogger(__name__)
router = APIRouter()
APP_ROOT = Path(__file__).resolve().parents[3]  # the release folder: .versi sits there
DEVELOPER = "DEVELOPER"
REQUEST = "cek"
DEDUP_S = 120  # a press within 2 min of the last request is the same request
STATUS_MAX = 64 * 1024
# status.json's keys as additions C lists them; anything else is not shown
STATUS_KEYS = (
    "terpasang",
    "tujuan",
    "langkah",
    "hasil",
    "kode",
    "pemicu",
    "jeda",
    "diperiksa",
    "waktu",
    "pesan",
)
TEXT_MAX = 300


def versi_app() -> str | None:
    """The running release as installed (`.versi`, no leading v); None on a dev checkout."""
    try:
        raw = (APP_ROOT / ".versi").read_text(encoding="utf-8").strip()
    except OSError:
        return None
    return raw.removeprefix("v")[:64] or None


class HoldIn(BaseModel):
    aktif: bool
    ttl: int = Field(default=TTL_S, ge=0, le=TTL_MAX_S)  # agen-lokasi releases with 0
    kosongkan: bool = False  # "Update sekarang": end the passes whose barrier has not opened yet

    @model_validator(mode="after")
    def _ttl_when_on(self) -> "HoldIn":
        if self.aktif and self.ttl < 1:
            raise ValueError("ttl 1..3600 when aktif")
        return self


def _siap(svc: Services, on: bool) -> dict[str, Any]:
    """`siap`: held and every lane IDLE, so nothing is mid-visit and none can start; never while
    a barrier moves or is watched, or Palang Darurat holds one up: the restart would forget it."""
    start_lanes(svc)
    states = {lane_id: str(c.machine.state) for lane_id, c in svc.lanes.items()}
    idle = all(s == State.IDLE for s in states.values())
    busy = any(io.emergency() or io.moving() for io in svc.lane_io.values())
    return {"siap": on and idle and not busy, "lajur": states}


def _hold_router(token_file: str | None) -> APIRouter:
    held = APIRouter(dependencies=[Depends(bearer(token_file))])

    @held.post("/maintenance-hold")
    @held.post("/pemeliharaan", include_in_schema=False)  # agen-lokasi until 1.5.x
    async def pemeliharaan(body: HoldIn, svc: Svc) -> dict[str, Any]:
        """The updater's hold, refreshed while it waits for empty lanes and installs; `siap`:
        every lane is IDLE, so nothing is mid-visit."""
        now = svc.clock.now()
        was = svc.hold.on(now)
        svc.hold.set(body.aktif, body.ttl, now)
        if was != body.aktif:
            log.warning("update hold %s (ttl %ss)", "on" if body.aktif else "off", body.ttl)
        if body.aktif and body.kosongkan:
            start_lanes(svc)
            for lane in svc.lanes.values():
                await lane.clear_for_update()
        until = svc.hold.until.isoformat() if svc.hold.until else None
        return {"aktif": body.aktif, "sampai": until, **_siap(svc, body.aktif)}

    return held


async def _developer(svc: Services, staff: uuid.UUID | None) -> m.User:
    """The signed-in Developer: the web proxy already refused other roles, checked again here."""
    if staff is None:
        raise HTTPException(401, {"reason": "NOT_SIGNED_IN"})
    async with svc.sessions() as s:
        user = await s.get(m.User, staff)
    if user is None or user.deleted_at is not None or user.role != DEVELOPER:
        raise HTTPException(403, {"reason": "DEVELOPER_ONLY"})
    return user


StaffId = Annotated[uuid.UUID | None, Header(alias="x-staff-id")]


def _status(path: Path) -> dict[str, Any] | None:
    """status.json's known keys (root writes it, still checked: shown on the tablet); None when
    missing or unreadable."""
    try:
        with path.open("rb") as f:
            raw = f.read(STATUS_MAX + 1)
        data = json.loads(raw)
    except (OSError, ValueError):
        return None
    if len(raw) > STATUS_MAX or not isinstance(data, dict):
        return None
    out: dict[str, Any] = {}
    for key in STATUS_KEYS:
        v = data.get(key)
        if isinstance(v, bool) or v is None:
            out[key] = v
        elif isinstance(v, str):
            out[key] = v[:TEXT_MAX]
    return out


def _pending(folder: Path) -> str | None:
    """When the request still waiting was made (the updater deletes it as it takes it)."""
    try:
        made = (folder / REQUEST).stat().st_mtime
    except OSError:
        return None
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(made))


@router.get("/updates")
async def status(svc: Svc, x_staff_id: StaffId = None) -> dict[str, Any]:
    await _developer(svc, x_staff_id)
    cfg = svc.cfg.pembaruan
    found = _status(Path(cfg.status_file))
    base = {"versi_app": versi_app(), "diminta": _pending(Path(cfg.minta_dir))}
    if found is None:
        return {"tersedia": False, **base}
    return {"tersedia": True, **found, **base}


def _ask(folder: Path, body: bytes) -> str:
    """`cek` written whole (a temporary file renamed over, never through a link) unless one younger
    than DEDUP_S waits: "diminta", "sudah-diminta", or "tidak-ada" without the folder."""
    if not folder.is_dir():
        return "tidak-ada"
    try:
        if time.time() - (folder / REQUEST).stat().st_mtime < DEDUP_S:
            return "sudah-diminta"
    except OSError:
        pass  # none waiting
    tmp = folder / f"{REQUEST}.tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o640)
    try:
        os.write(fd, body)
        os.fsync(fd)
    finally:
        os.close(fd)
    os.replace(tmp, folder / REQUEST)
    return "diminta"


@router.post("/updates/checks")
async def cek(svc: Svc, x_staff_id: StaffId = None) -> dict[str, Any]:
    """ "Cek pembaruan": the updater asks the cloud now and installs a newer target (it still
    waits for empty lanes). A second press within 2 min changes nothing."""
    user = await _developer(svc, x_staff_id)
    folder = Path(svc.cfg.pembaruan.minta_dir)
    body = json.dumps({"waktu": svc.clock.now().isoformat(), "oleh": user.code}).encode()
    try:
        hasil = _ask(folder, body)  # a few calls on a local disk
    except OSError as e:
        log.error("update request not written in %s: %s", folder, e)
        raise HTTPException(503, {"reason": "UPDATER_NO_ACCESS"}) from e
    if hasil == "tidak-ada":
        raise HTTPException(503, {"reason": "UPDATER_MISSING"})
    await _audit(svc, user, hasil)
    return {"diminta": hasil == "diminta", "sudah": hasil == "sudah-diminta"}


async def _audit(svc: Services, user: m.User, hasil: str) -> None:
    log.warning("update check asked by %s: %s", user.label, hasil)
    async with svc.sessions() as s, s.begin():
        detail = {"oleh": user.label, "hasil": hasil}
        s.add(m.AuditAkses(by=user.id, action="PEMBARUAN_CEK", detail=detail))


def routers(token_file: str | None) -> list[APIRouter]:
    return [router, _hold_router(token_file)]

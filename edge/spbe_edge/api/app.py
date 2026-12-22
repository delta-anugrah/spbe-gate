"""Edge processing API (SPEC-EDGE §7) under /api: cameras, ANPR, faces, the gate lanes.

Pages and data are the web app's (apps/web), which forwards the rest of /api here. Only
reachable from this machine (127.0.0.1) until PIN/JWT login lands with the rest of M4."""

import os
from collections.abc import AsyncIterator, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from pathlib import Path

from fastapi import APIRouter, FastAPI
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from spbe_edge.api import (
    anpr,
    anpr_cameras,
    barrier,
    esp32_traffic,
    face,
    lanes,
    pembaruan,
    receipts,
    recording,
    rfid,
    speaker,
)
from spbe_edge.api.deps import Services, Svc
from spbe_edge.config import load_config
from spbe_edge.devices.base import FrameSource
from spbe_edge.devices.camera import CameraRegistry, CaptureSource
from spbe_edge.devices.pushed_source import PushedSource
from spbe_edge.pemeliharaan import Hold
from spbe_edge.vision.anpr.engine import load_anpr
from spbe_edge.vision.face.crypto import load_face_key
from spbe_edge.vision.face.engine import load_face_engine

EDGE = Path(__file__).resolve().parents[2]
Lifespan = Callable[[FastAPI], AbstractAsyncContextManager[None]]

system = APIRouter()

# What agen-lokasi has yet to send, via ix_outbox_unsent; no site row: not activated, no light
_OUTBOX = text(
    "SELECT EXISTS (SELECT 1 FROM sites WHERE deleted_at IS NULL) AS active,"
    " (SELECT count(*) FROM outbox WHERE sent_at IS NULL) AS pending,"
    " (SELECT extract(epoch FROM now() - created_at)::float FROM outbox"
    "  WHERE sent_at IS NULL ORDER BY seq LIMIT 1) AS oldest_age_s"
)


@system.get("/health")
async def health(svc: Svc) -> dict[str, object]:
    db_ok, outbox = False, None
    try:
        async with svc.sessions() as s:
            await s.execute(text("SELECT 1"))
            db_ok = True
            row = (await s.execute(_OUTBOX)).one()
        if row.active:
            outbox = {"pending": row.pending, "oldest_age_s": row.oldest_age_s}
    except Exception:  # the answer to "is the DB up?" is the point here
        pass
    cameras = {
        lane.id: _camera_ok(svc.cameras.get(lane.face_camera))
        for lane in svc.cfg.lanes
        if lane.face_camera is not None
    }
    io = {mod_id: module.ok for mod_id, module in svc.io.items()}  # every module but sim
    # the running real readers; a sim reader is left out, so the light shows "simulasi"
    rfid = {r.code: r.connected for r in svc.rfid.status() if svc.rfid.sim(r.code) is None}
    anpr = svc.anpr_cameras.health()  # the Kamera ANPR page's cameras
    up = db_ok and all(io.values()) and all(rfid.values()) and all(anpr.values())
    status = "ok" if up else "degraded"
    now = svc.clock.now().isoformat()
    last_ok = {
        "db": last_seen_ok(svc.last_ok, "db", {"": db_ok}, now)[""],
        **{
            kind: last_seen_ok(svc.last_ok, kind, states, now)
            for kind, states in (("cameras", cameras), ("io", io), ("rfid", rfid), ("anpr", anpr))
        },
    }
    return {
        "status": status,
        "db": db_ok,
        "cameras": cameras,
        "io": io,
        "rfid": rfid,
        "anpr": anpr,
        "outbox": outbox,
        "last_ok": last_ok,
        "pemeliharaan": svc.hold.on(svc.clock.now()),  # the tablet's "Sedang pembaruan" banner
        "versi": pembaruan.versi_app(),  # the tablet reloads itself once this changes
    }


def last_seen_ok(
    store: dict[str, str], kind: str, states: dict[str, bool], now: str
) -> dict[str, str | None]:
    """Stamp `now` on each device of `kind` that is up; answer each last stamp (None: never)."""
    for code, ok in states.items():
        if ok:
            store[f"{kind}:{code}"] = now
    return {code: store.get(f"{kind}:{code}") for code in states}


def _camera_ok(source: FrameSource) -> bool:
    if isinstance(source, PushedSource):  # frames come only while the tablet shows a face view
        return True
    if isinstance(source, CaptureSource):  # not latest(): that read would turn a webcam on
        return not source.failed
    return source.latest() is not None


def create_app(services: Services, *, lifespan: Lifespan | None = None) -> FastAPI:
    app = FastAPI(title="SPBE Gate edge", lifespan=lifespan)
    app.state.services = services
    app.include_router(system, prefix="/api")
    app.include_router(face.router, prefix="/api")
    app.include_router(anpr.router, prefix="/api")
    app.include_router(lanes.router, prefix="/api")
    app.include_router(rfid.router, prefix="/api")
    app.include_router(anpr_cameras.router, prefix="/api")
    app.include_router(barrier.router, prefix="/api")
    app.include_router(esp32_traffic.router, prefix="/api")
    app.include_router(receipts.router, prefix="/api")
    app.include_router(recording.router, prefix="/api")
    app.include_router(speaker.router, prefix="/api")
    for r in pembaruan.routers(services.cfg.serah.token_file):
        app.include_router(r, prefix="/api")
    return app


def create_app_from_env() -> FastAPI:
    """uvicorn factory: config from SPBE_CONFIG (+ SPBE_* env), key from FACE_TEMPLATE_KEY, files
    under SPBE_DATA_DIR."""
    cfg = load_config(os.environ.get("SPBE_CONFIG", "config.yaml"))
    engine = create_async_engine(cfg.db.url, pool_pre_ping=True)
    try:
        plate_models = load_anpr(cfg.anpr, EDGE)
    except FileNotFoundError:  # face still works; /api/anpr answers 503 NO_ANPR_MODELS
        plate_models = None
    services = Services(
        cfg=cfg,
        sessions=async_sessionmaker(engine, expire_on_commit=False),
        face=load_face_engine(cfg.face, EDGE / "models"),
        cameras=CameraRegistry(),
        face_key=load_face_key(),
        anpr=plate_models,
        hold=Hold.load(Path(cfg.pembaruan.hold_file)),
    )

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        for lane in cfg.lanes:  # an RTSP camera grabs from now on; a webcam waits for a reader
            if lane.face_camera is not None:
                services.cameras.get(lane.face_camera)
        await barrier.apply_saved(services)  # the Palang tab's relay numbers over config.yaml's
        lanes.start_lanes(services)  # on the bus from the start, not only once the tablet asks
        yield
        await lanes.stop_lanes(services)  # their background reads use the cameras and the DB
        services.cameras.stop()
        await engine.dispose()

    return create_app(services, lifespan=lifespan)

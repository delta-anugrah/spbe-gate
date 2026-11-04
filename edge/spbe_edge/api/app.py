"""Edge HTTP API (SPEC-EDGE §7) under /api, plus the tablet's static export at /.

So far: face enrollment and face test. Only reachable from this machine (127.0.0.1) until
PIN/JWT login lands with the rest of M4."""

import os
from collections.abc import AsyncIterator, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from pathlib import Path

from fastapi import APIRouter, FastAPI
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from spbe_edge.api import anpr, documents, face, lanes, vehicles, visits
from spbe_edge.api.deps import Services, Svc
from spbe_edge.config import load_config
from spbe_edge.devices.base import FrameSource
from spbe_edge.devices.camera import CameraRegistry, CaptureSource
from spbe_edge.vision.anpr.engine import load_anpr
from spbe_edge.vision.face.crypto import load_face_key
from spbe_edge.vision.face.engine import load_face_engine

EDGE = Path(__file__).resolve().parents[2]
TABLET_OUT = EDGE.parent / "tablet" / "out"
Lifespan = Callable[[FastAPI], AbstractAsyncContextManager[None]]

system = APIRouter()


@system.get("/health")
async def health(svc: Svc) -> dict[str, object]:
    try:
        async with svc.sessions() as s:
            await s.execute(text("SELECT 1"))
        db_ok = True
    except Exception:  # the answer to "is the DB up?" is the point here
        db_ok = False
    cameras = {
        lane.id: _camera_ok(svc.cameras.get(lane.face_camera))
        for lane in svc.cfg.lanes
        if lane.face_camera is not None
    }
    return {"status": "ok" if db_ok else "degraded", "db": db_ok, "cameras": cameras}


def _camera_ok(source: FrameSource) -> bool:
    if isinstance(source, CaptureSource):  # not latest(): that read would turn a webcam on
        return not source.failed
    return source.latest() is not None


def create_app(
    services: Services, *, tablet_dir: Path | None = TABLET_OUT, lifespan: Lifespan | None = None
) -> FastAPI:
    app = FastAPI(title="SPBE Gate edge", lifespan=lifespan)
    app.state.services = services
    app.include_router(system, prefix="/api")
    app.include_router(face.router, prefix="/api")
    app.include_router(anpr.router, prefix="/api")
    app.include_router(vehicles.router, prefix="/api")
    app.include_router(documents.router, prefix="/api")
    app.include_router(lanes.router, prefix="/api")
    app.include_router(visits.router, prefix="/api")
    if tablet_dir is not None and tablet_dir.is_dir():
        app.mount("/", StaticFiles(directory=tablet_dir, html=True), name="tablet")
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
        data_dir=Path(os.environ.get("SPBE_DATA_DIR", "data")),
    )

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        for lane in cfg.lanes:  # an RTSP camera grabs from now on; a webcam waits for a reader
            if lane.face_camera is not None:
                services.cameras.get(lane.face_camera)
        yield
        await lanes.stop_lanes(services)  # their background reads use the cameras and the DB
        services.cameras.stop()
        await engine.dispose()

    return create_app(services, lifespan=lifespan)

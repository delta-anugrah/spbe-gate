"""PUT /anpr-secrets/{code} and GET /anpr/cameras (ADR 0004): the Kamera ANPR page hands a camera's
password to the edge, which seals it (the web app never holds the key), and sees whether it
answers; the lane's plate source follows at once."""

import asyncio
from collections.abc import AsyncIterator
from pathlib import Path

import httpx
import pytest
from helpers import ListSource, Scripted
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from test_anpr_cameras import add_camera
from test_frame_sources import FakeCapture

from spbe_edge.api.app import create_app
from spbe_edge.api.deps import Services
from spbe_edge.config import load_config
from spbe_edge.db import models as m
from spbe_edge.devices.camera import CameraRegistry, CaptureSource, open_camera

CFG = load_config(Path(__file__).parents[1] / "config.example.yaml")
Sessions = async_sessionmaker[AsyncSession]


@pytest.fixture
async def edge(db: Sessions, face_key: bytes) -> AsyncIterator[tuple[httpx.AsyncClient, Services]]:
    svc = Services(
        cfg=CFG,
        sessions=db,
        face=Scripted({}).engine(),
        cameras=CameraRegistry(lambda _cfg: ListSource([])),
        face_key=face_key,
    )
    transport = httpx.ASGITransport(app=create_app(svc))
    async with httpx.AsyncClient(transport=transport, base_url="http://edge") as http:
        yield http, svc


async def test_a_password_is_sealed_and_the_lane_reads_with_it(
    edge: tuple[httpx.AsyncClient, Services], db: Sessions
) -> None:
    http, svc = edge
    await add_camera(db, svc.face_key, password=None)

    put = await http.put("/api/v1/anpr-secrets/ANPR-001", json={"password": "baru:123"})
    sources = (await http.get("/api/v1/anpr/sources")).json()
    [camera] = (await http.get("/api/v1/anpr/cameras")).json()

    assert put.status_code == 204
    async with db() as s:
        sealed = await s.scalar(select(m.AnprCamera.password_enc))
    assert sealed is not None and b"baru" not in sealed
    assert svc.anpr_cameras.for_lane(CFG.lanes[0]).url == (
        "rtsp://admin:baru%3A123@192.168.1.64:554/Streaming/Channels/101"
    )
    assert camera == {"code": "ANPR-001", "lane": "IN-1", "has_password": True, "live": True}
    assert [s["id"] for s in sources] == ["lane:IN-1"]  # OUT-1 has no camera on the page
    assert "baru" not in str(sources)  # the address with its password never leaves the edge


async def test_health_never_opens_a_plate_camera_and_a_dropped_one_degrades_it(
    db: Sessions, face_key: bytes
) -> None:
    opened: list[int | str] = []
    live = FakeCapture(10_000)

    def opener(src: int | str) -> FakeCapture:
        opened.append(src)  # streams until cut below, then never opens again
        return live if len(opened) == 1 else FakeCapture(0, opened=False)

    svc = Services(
        cfg=CFG,
        sessions=db,
        face=Scripted({}).engine(),
        cameras=CameraRegistry(  # the face camera stays the config's tablet
            lambda cfg: (
                CaptureSource(cfg.url, opener=opener) if cfg.driver == "rtsp" else open_camera(cfg)
            )
        ),
        face_key=face_key,
    )
    await add_camera(db, face_key)
    await svc.anpr_cameras.reload()
    transport = httpx.ASGITransport(app=create_app(svc))
    try:
        async with httpx.AsyncClient(transport=transport, base_url="http://edge") as http:
            before = (await http.get("/api/v1/health")).json()
            await asyncio.sleep(0.1)
            assert opened == []  # every page polls health: it must not open the stream
            svc.cameras.get(svc.anpr_cameras.for_lane(CFG.lanes[0]))  # a plate read opens it
            await asyncio.sleep(0.1)
            fresh = (await http.get("/api/v1/health")).json()
            live.left = 0  # the stream drops: its last frame goes with it
            await asyncio.sleep(0.1)
            dropped = (await http.get("/api/v1/health")).json()
    finally:
        svc.cameras.stop()

    assert (before["anpr"], before["status"]) == ({"ANPR-001": True}, "ok")  # not known down
    assert (fresh["anpr"], fresh["status"]) == ({"ANPR-001": True}, "ok")
    assert (dropped["anpr"], dropped["status"]) == ({"ANPR-001": False}, "degraded")
    assert fresh["last_ok"]["anpr"]["ANPR-001"] is not None
    assert dropped["last_ok"]["anpr"] == fresh["last_ok"]["anpr"]  # down: keeps when it was last up


async def test_only_a_saved_camera_takes_a_password_and_only_a_short_one(
    edge: tuple[httpx.AsyncClient, Services],
) -> None:
    http, _ = edge

    unknown = await http.put("/api/v1/anpr-secrets/ANPR-404", json={"password": "x"})
    empty = await http.put("/api/v1/anpr-secrets/ANPR-404", json={"password": ""})
    long = await http.put("/api/v1/anpr-secrets/ANPR-404", json={"password": "x" * 129})

    assert unknown.status_code == 404 and unknown.json()["detail"]["reason"] == "UNKNOWN_CAMERA"
    assert (empty.status_code, long.status_code) == (422, 422)

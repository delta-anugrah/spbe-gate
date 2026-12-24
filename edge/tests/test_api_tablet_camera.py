"""The tablet's own camera as a lane's face camera (driver tablet): the web app pushes its frames,
the edge checks faces in them as in any other camera's (SPEC-EDGE §3.5)."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import cv2
import httpx
import pytest
from helpers import ListSource, Scripted, textured
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from spbe_edge.api import face as face_api
from spbe_edge.api.app import create_app
from spbe_edge.api.deps import Services
from spbe_edge.config import CameraConfig, Settings, load_config
from spbe_edge.devices.base import FrameSource
from spbe_edge.devices.camera import CameraRegistry
from spbe_edge.devices.pushed_source import PushedSource

EXAMPLE = load_config(Path(__file__).parents[1] / "config.example.yaml")


def _with_face_camera(camera: CameraConfig) -> Settings:
    lanes = [
        lane.model_copy(update={"face_camera": camera}) if lane.id == "IN-1" else lane
        for lane in EXAMPLE.lanes
    ]
    return EXAMPLE.model_copy(update={"lanes": lanes})


CFG = _with_face_camera(CameraConfig(url="tablet-in-1", driver="tablet"))
BASE = _with_face_camera(CameraConfig(url="rtsp://10.10.1.12/stream1", driver="rtsp"))
FACE = 1
SCRIPT = {FACE: (1, (1.0, 0.0, 0.0), 0.95)}
FRAME = cv2.imencode(".png", textured(tag=FACE))[1].tobytes()  # lossless: the tag pixel stays
URL = "/api/v1/cameras/IN-1/frame?device=0190f000-0000-7000-8000-00000000000a"
Sessions = async_sessionmaker[AsyncSession]


def _open(cfg: CameraConfig) -> FrameSource:
    return PushedSource() if cfg.driver == "tablet" else ListSource([])


@asynccontextmanager
async def _edge(cfg: Settings, db: Sessions, face_key: bytes) -> AsyncIterator[httpx.AsyncClient]:
    services = Services(
        cfg=cfg,
        sessions=db,
        face=Scripted(SCRIPT).engine(),
        cameras=CameraRegistry(_open),
        face_key=face_key,
    )
    transport = httpx.ASGITransport(app=create_app(services))
    async with httpx.AsyncClient(transport=transport, base_url="http://edge") as http:
        yield http


@pytest.fixture
async def http(db: Sessions, face_key: bytes) -> AsyncIterator[httpx.AsyncClient]:
    async with _edge(CFG, db, face_key) as client:
        yield client


async def test_a_pushed_frame_comes_back_with_the_face_the_edge_sees_in_it(
    http: httpx.AsyncClient,
) -> None:
    before = await http.get("/api/v1/face/cameras")
    r = await http.post(URL, content=FRAME)
    after = await http.get("/api/v1/face/cameras")

    assert before.json() == [{"lane": "IN-1", "on": False, "tablet": True}]
    assert r.status_code == 200 and r.json()["box"] is not None
    assert after.json() == [{"lane": "IN-1", "on": True, "tablet": True}]


async def test_a_frame_for_the_guide_alone_is_kept_without_looking_for_a_face(
    http: httpx.AsyncClient,
) -> None:
    r = await http.post(URL + "&seen=false", content=FRAME)
    listed = await http.get("/api/v1/face/cameras")

    assert r.status_code == 204 and listed.json()[0]["on"] is True


async def test_another_device_waits_while_the_lane_camera_is_sending(
    http: httpx.AsyncClient,
) -> None:
    await http.post(URL, content=FRAME)
    r = await http.post(URL.replace("000a", "000b"), content=FRAME)

    assert (r.status_code, r.json()["detail"]["reason"]) == (409, "CAMERA_IN_USE")


async def test_refuses_what_is_not_a_picture_or_too_big(
    http: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    junk = await http.post(URL, content=b"not a picture")
    device = await http.post("/api/v1/cameras/IN-1/frame?device=a/b", content=FRAME)
    monkeypatch.setattr(face_api, "MAX_FRAME_BYTES", len(FRAME) - 1)
    big = await http.post(URL, content=FRAME)

    assert (junk.status_code, junk.json()["detail"]["reason"]) == (422, "BAD_FRAME")
    assert device.status_code == 422
    assert (big.status_code, big.json()["detail"]["reason"]) == (413, "FRAME_TOO_BIG")


async def test_with_no_device_sending_the_face_steps_stop_at_once(http: httpx.AsyncClient) -> None:
    verify = await http.post("/api/v1/face/verify", json={"lane": "IN-1"})
    draft = await http.post("/api/v1/face/drafts?lane=IN-1", json={"consent": True})
    switch = await http.put("/api/v1/face/cameras/IN-1", json={"on": False})

    for r in (verify, draft):
        assert (r.status_code, r.json()["detail"]["reason"]) == (409, "CAMERA_OFF")
    assert (switch.status_code, switch.json()["detail"]["reason"]) == (409, "CAMERA_NOT_SWITCHABLE")


async def test_only_a_tablet_camera_takes_frames(db: Sessions, face_key: bytes) -> None:
    async with _edge(BASE, db, face_key) as http:
        r = await http.post(URL, content=FRAME)

    assert (r.status_code, r.json()["detail"]["reason"]) == (409, "NOT_TABLET_CAMERA")


async def test_a_frame_for_an_unknown_lane_is_refused(db: Sessions, face_key: bytes) -> None:
    async with _edge(CFG, db, face_key) as http:
        r = await http.post(URL.replace("IN-1", "XX-9"), content=FRAME)

    assert r.status_code == 404

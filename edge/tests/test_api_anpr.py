"""Plate reading over the edge API: seeded DB, fake plate models, scripted camera."""

from collections.abc import AsyncIterator
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path

import httpx
import numpy as np
import pytest
from helpers import ListSource, Scripted
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from spbe_edge.api import anpr as anpr_api
from spbe_edge.api.app import create_app
from spbe_edge.api.deps import Services
from spbe_edge.config import Settings, load_config
from spbe_edge.devices.base import Image
from spbe_edge.devices.camera import CameraRegistry
from spbe_edge.vision.anpr.base import PlateBox
from spbe_edge.vision.anpr.fakes import FakeDetector, FakeOcr

EDGE = Path(__file__).parents[1]
EXAMPLE = load_config(EDGE / "config.example.yaml")  # IN-1 and OUT-1 have their own ANPR camera
DEV = load_config(EDGE / "config.dev.yaml")  # both lanes share one ANPR camera (a gate video)
BOX = PlateBox((10, 10, 100, 40), 0.9)
Sessions = async_sessionmaker[AsyncSession]


def frames(n: int) -> ListSource:
    return ListSource([np.full((120, 160, 3), i, np.uint8) for i in range(n)])


def services(db: Sessions, cfg: Settings, plates: tuple[FakeDetector, FakeOcr] | None) -> Services:
    camera = frames(5)
    return Services(
        cfg=cfg,
        sessions=db,
        face=Scripted({}).engine(),
        cameras=CameraRegistry(lambda _cfg: camera),
        face_key=bytes(32),
        anpr=plates,
    )


def client(
    db: Sessions,
    cfg: Settings,
    plates: tuple[FakeDetector, FakeOcr] | None,
    svc: Services | None = None,
) -> httpx.AsyncClient:
    app = create_app(svc or services(db, cfg, plates))
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://edge")


@pytest.fixture
async def http(db: Sessions) -> AsyncIterator[httpx.AsyncClient]:
    async with client(db, EXAMPLE, (FakeDetector([BOX]), FakeOcr([("B 9123 KXA", 0.95)]))) as c:
        yield c


async def test_sources_are_lane_cameras_plus_test_videos(
    db: Sessions, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "gate.mp4").write_bytes(b"")
    (tmp_path / "notes.txt").write_text("not a video")
    monkeypatch.setenv(anpr_api.TEST_VIDEOS_ENV, str(tmp_path))

    async with client(db, EXAMPLE, None) as http:
        sources = (await http.get("/api/v1/anpr/sources")).json()

    assert sources == [
        {"id": "lane:IN-1", "label": "Kamera IN-1", "video": False},
        {"id": "lane:OUT-1", "label": "Kamera OUT-1", "video": False},
        {"id": "video:gate.mp4", "label": "Video gate.mp4", "video": True},
    ]


async def test_lanes_sharing_one_camera_are_one_source(db: Sessions) -> None:
    async with client(db, DEV, None) as http:
        sources = (await http.get("/api/v1/anpr/sources")).json()

    assert sources == [{"id": "lane:IN-1", "label": "Kamera IN-1, OUT-1", "video": True}]


@dataclass
class FakeVideo:
    playing: bool = False

    def latest(self) -> tuple[Image, datetime] | None:
        return None

    async def frames(self, n: int, interval_ms: int) -> list[tuple[Image, datetime]]:
        return []

    def play(self) -> None:
        self.playing = True

    def pause(self) -> None:
        self.playing = False


async def test_a_test_video_can_be_played_and_paused_a_live_camera_cannot(db: Sessions) -> None:
    video = FakeVideo()
    svc = replace(services(db, DEV, None), cameras=CameraRegistry(lambda _cfg: video))
    source = {"source": "lane:IN-1"}
    async with client(db, DEV, None, svc) as http:
        assert (await http.get("/api/v1/anpr/playback", params=source)).json() == {"playing": False}
        played = await http.put("/api/v1/anpr/playback", json={**source, "playing": True})
        assert played.json() == {"playing": True} and video.playing
        paused = await http.put("/api/v1/anpr/playback", json={**source, "playing": False})
        assert paused.json() == {"playing": False} and not video.playing

    async with client(db, EXAMPLE, None) as http:  # its lanes have RTSP cameras
        r = await http.put("/api/v1/anpr/playback", json={**source, "playing": True})

    assert r.status_code == 409 and r.json()["detail"]["reason"] == "NOT_A_VIDEO"


async def test_a_typed_plate_gets_the_form_the_anpr_reads(http: httpx.AsyncClient) -> None:
    ok = await http.get("/api/v1/anpr/plate", params={"text": "b9123kxa"})
    bad = await http.get("/api/v1/anpr/plate", params={"text": "bukan plat"})

    assert ok.json() == {"display": "B 9123 KXA", "key": "B9123KXA"}
    assert (bad.status_code, bad.json()["detail"]["reason"]) == (422, "BAD_PLATE")


async def test_read_votes_a_plate_and_finds_the_registered_vehicle(http: httpx.AsyncClient) -> None:
    r = await http.post("/api/v1/anpr/read", json={"source": "lane:IN-1"})

    assert r.status_code == 200
    body = r.json()
    assert (body["plate"], body["key"], body["votes"], body["frames"]) == (
        "B 9123 KXA",
        "B9123KXA",
        5,
        5,
    )
    assert body["vehicle"] == {
        "plate": "B 9123 KXA",
        "type": "SKID_TANK",
        "company": "PT Trans Gas Nusantara",
    }


async def test_unregistered_plate_has_no_vehicle(db: Sessions) -> None:
    async with client(db, EXAMPLE, (FakeDetector([BOX]), FakeOcr([("D 1234 XYZ", 0.95)]))) as http:
        body = (await http.post("/api/v1/anpr/read", json={"source": "lane:IN-1"})).json()

    assert (body["plate"], body["vehicle"]) == ("D 1234 XYZ", None)


async def test_no_plate_in_view_reads_as_empty(db: Sessions) -> None:
    async with client(db, EXAMPLE, (FakeDetector([]), FakeOcr([("B 1 A", 0.9)]))) as http:
        body = (await http.post("/api/v1/anpr/read", json={"source": "lane:IN-1"})).json()

    assert (body["plate"], body["votes"], body["vehicle"]) == (None, 0, None)


@pytest.mark.parametrize("source", ["lane:XX-9", "video:../../secret.mp4", "rtsp://somewhere"])
async def test_only_listed_sources_can_be_opened(http: httpx.AsyncClient, source: str) -> None:
    for r in (
        await http.post("/api/v1/anpr/read", json={"source": source}),
        await http.get("/api/v1/anpr/capture", params={"source": source}),
        await http.get("/api/v1/anpr/capture.jpg", params={"source": source}),
        await http.get("/api/v1/anpr/scan", params={"source": source}),
    ):
        assert r.status_code == 404 and r.json()["detail"]["reason"] == "UNKNOWN_SOURCE"


async def test_capture_is_the_plate_the_live_preview_read_with_its_picture(db: Sessions) -> None:
    detector, ocr = FakeDetector([BOX]), FakeOcr([("B 9123 KXA", 0.95)])
    svc = services(db, EXAMPLE, (detector, ocr))
    img = np.full((120, 160, 3), 7, np.uint8)
    source = {"source": "lane:IN-1"}
    async with client(db, EXAMPLE, None, svc) as http:
        assert (await http.get("/api/v1/anpr/capture", params=source)).json() is None
        assert (await http.get("/api/v1/anpr/capture.jpg", params=source)).status_code == 404
        assert (await http.get("/api/v1/anpr/scan", params=source)).json() is None
        for _ in range(2):  # what the live preview does with every frame it analyses
            anpr_api._find_and_capture(img, "lane:IN-1", svc.plates, detector, ocr, EXAMPLE.anpr)

        body = (await http.get("/api/v1/anpr/capture", params=source)).json()
        picture = await http.get("/api/v1/anpr/capture.jpg", params=source)
        scan = (await http.get("/api/v1/anpr/scan", params=source)).json()

    assert (scan["texts"], scan["plate"]) == (1, "B 9123 KXA")
    assert (body["plate"], body["key"], body["vehicle"]["type"]) == (
        "B 9123 KXA",
        "B9123KXA",
        "SKID_TANK",
    )
    assert picture.headers["content-type"] == "image/jpeg" and picture.content[:2] == b"\xff\xd8"


async def test_without_ocr_models_anpr_is_unavailable(db: Sessions) -> None:
    async with client(db, EXAMPLE, None) as http:
        r = await http.post("/api/v1/anpr/read", json={"source": "lane:IN-1"})

    assert r.status_code == 503 and r.json()["detail"]["reason"] == "NO_ANPR_MODELS"


def test_capture_picture_draws_the_plate_it_found_on_a_copy() -> None:
    img = np.full((120, 160, 3), 128, np.uint8)
    ocr = FakeOcr([("B 9123 KXA", 0.95)])
    found = anpr_api._find_plates(img, FakeDetector([BOX]), ocr, EXAMPLE.anpr)

    view = anpr_api._draw_plates(img, found)

    assert found[1] is not None and found[1].plate.display == "B 9123 KXA"
    assert (view != 128).any() and (img == 128).all()  # the camera frame stays untouched


def test_capture_picture_enlarges_a_small_plate_in_the_corner() -> None:
    img = np.full((720, 1280, 3), 128, np.uint8)
    img[400:420, 600:660] = 255  # a small plate, 60x20
    box = PlateBox((600, 400, 60, 20), 0.9)
    ocr = FakeOcr([("B 2590 UZB", 0.95)])
    found = anpr_api._find_plates(img, FakeDetector([box]), ocr, EXAMPLE.anpr)

    view = anpr_api._draw_plates(img, found)

    corner = view[: 720 // 3 + 20, 1280 - 1280 // 3 - 20 :]
    assert (corner == 255).sum() > 60 * 20 * 4  # the plate, several times its own size
    assert (img[:240, 853:] == 128).all()  # the camera frame stays untouched

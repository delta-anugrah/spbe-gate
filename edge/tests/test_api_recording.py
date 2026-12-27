"""GET /recording: the tablet's Rekaman tab sees each plate camera's switch, whether it is being
recorded (its newest file still growing) and how much the folder holds."""

import os
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx
from helpers import ListSource, Scripted
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from test_anpr_cameras import add_camera

from spbe_edge.api.app import create_app
from spbe_edge.api.deps import Services
from spbe_edge.config import RecordingConfig, load_config
from spbe_edge.db import models as m
from spbe_edge.devices.camera import CameraRegistry

CFG = load_config(Path(__file__).parents[1] / "config.example.yaml")
Sessions = async_sessionmaker[AsyncSession]


async def _get(db: Sessions, face_key: bytes, rec: RecordingConfig) -> Any:
    svc = Services(
        cfg=CFG.model_copy(update={"recording": rec}),
        sessions=db,
        face=Scripted({}).engine(),
        cameras=CameraRegistry(lambda _cfg: ListSource([])),
        face_key=face_key,
    )
    transport = httpx.ASGITransport(app=create_app(svc))
    async with httpx.AsyncClient(transport=transport, base_url="http://edge") as http:
        res = await http.get("/api/v1/recording")
    assert res.status_code == 200
    return res.json()


def _file(path: Path, size: int, mtime: float) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"x" * size)
    os.utime(path, (mtime, mtime))


async def test_no_folder_set_lists_the_cameras_and_no_files(db: Sessions, face_key: bytes) -> None:
    await add_camera(db, face_key)

    body = await _get(db, face_key, RecordingConfig())

    assert body["configured"] is False and body["total_bytes"] == 0 and body["free_bytes"] is None
    assert body["cameras"] == [
        {
            "id": body["cameras"][0]["id"],
            "code": "ANPR-001", "name": "Plat IN-1", "lane": "IN-1", "enabled": True,
            "recording": True, "active": False, "newest": None, "bytes": 0,
        }
    ]  # fmt: skip


async def test_a_missing_folder_reads_empty(db: Sessions, face_key: bytes, tmp_path: Path) -> None:
    rec = RecordingConfig(dir=str(tmp_path / "belum"), mode="terus", segment_s=60)
    body = await _get(db, face_key, rec)

    assert body["configured"] is True and body["total_bytes"] == 0 and body["free_bytes"] is None
    assert (body["mode"], body["piece_s"]) == ("terus", 60)
    assert body["cameras"] == []


async def test_a_growing_file_is_active_a_stale_one_is_not(
    db: Sessions, face_key: bytes, tmp_path: Path
) -> None:
    row = await add_camera(db, face_key)
    now = int(time.time())  # whole seconds: the mtime reads back exactly
    _file(tmp_path / "ANPR-001" / "20261222T010000Z.mp4", 300, now - 700)
    _file(tmp_path / "ANPR-001" / "20261222T011000Z.mp4", 200, now - 10)
    _file(tmp_path / "ANPR-002" / "20261222T010000Z.mp4", 50, now)  # a camera since removed
    (tmp_path / "ANPR-001" / "catatan.txt").write_text("bukan rekaman")
    rec = RecordingConfig(dir=str(tmp_path))

    live = await _get(db, face_key, rec)
    _file(tmp_path / "ANPR-001" / "20261222T011000Z.mp4", 200, now - 120)
    async with db() as s:
        await s.execute(update(m.AnprCamera).where(m.AnprCamera.id == row).values(recording=False))
        await s.commit()
    stale = await _get(db, face_key, rec)

    [cam] = live["cameras"]
    assert cam["id"] == str(row) and cam["active"] is True and cam["bytes"] == 500
    at = datetime.fromtimestamp(now - 10, UTC).isoformat().replace("+00:00", "Z")
    assert cam["newest"] == {"file": "20261222T011000Z.mp4", "at": at, "bytes": 200}
    assert live["total_bytes"] == 550 and isinstance(live["free_bytes"], int)
    [off] = stale["cameras"]
    assert (off["recording"], off["active"]) == (False, False)


async def test_mode_gerakan_is_active_while_its_pieces_are_fresh(
    db: Sessions, face_key: bytes, tmp_path: Path
) -> None:
    await add_camera(db, face_key)
    now = int(time.time())
    _file(tmp_path / "ANPR-001" / "20261222T010000Z.mp4", 300, now - 3600)  # the last kept clip
    _file(tmp_path / "ANPR-001" / "tmp" / "20261222T020000Z.mp4", 40, now - 5)  # still judged

    body = await _get(db, face_key, RecordingConfig(dir=str(tmp_path)))

    [cam] = body["cameras"]
    assert body["mode"] == "gerakan" and body["piece_s"] == 30 and cam["active"] is True
    assert cam["bytes"] == 300 and cam["newest"]["file"] == "20261222T010000Z.mp4"

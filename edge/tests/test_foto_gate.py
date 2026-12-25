"""The gate CCTV's photo per pass (spbe_edge/foto_gate.py): taken beside the pass, never in its
way. A camera that hangs or fails leaves no row, and the barrier opens without waiting."""

import asyncio
import hashlib
import os
import threading
import time
import uuid
from collections.abc import AsyncIterator
from pathlib import Path

import cv2
import httpx
import numpy as np
import pytest
from helpers import ListSource, Scripted
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from test_api_lanes import CFG, NOTE, SCRIPT, TRUCK_TAG, Gate, SeedClock, at_out, record

from spbe_edge import foto_gate
from spbe_edge.api import face as face_api
from spbe_edge.api import lanes as lanes_api
from spbe_edge.api.app import create_app
from spbe_edge.api.deps import Services
from spbe_edge.config import CctvConfig
from spbe_edge.db import models as m
from spbe_edge.devices.camera import CameraRegistry

WEBP = b"RIFF\x00\x00\x00\x00WEBPVP8L fake"
URL = "rtsp://admin:kode@10.43.0.10:554/Streaming/Channels/101"
Sessions = async_sessionmaker[AsyncSession]


def foto(db: Sessions, tmp_path: Path, url: str = URL) -> foto_gate.FotoGate:
    cfg = CctvConfig(url=url, timeout_s=0.5, foto_dir=str(tmp_path / "foto"))
    return foto_gate.FotoGate(cfg, db)


def webps(folder: Path) -> dict[Path, bytes]:
    return {p: p.read_bytes() for p in folder.rglob("*.webp")}


async def rows(db: Sessions) -> list[m.GatePhoto]:
    async with db() as s:
        return list(await s.scalars(select(m.GatePhoto)))


def test_encode_makes_a_webp_960_wide() -> None:
    webp = foto_gate.encode(np.zeros((1080, 1920, 3), np.uint8))
    img = cv2.imdecode(np.frombuffer(webp, np.uint8), cv2.IMREAD_COLOR)

    assert webp[:4] == b"RIFF" and webp[8:12] == b"WEBP"
    assert img is not None and img.shape[:2] == (540, 960)


def test_encode_never_upscales_a_smaller_frame() -> None:
    webp = foto_gate.encode(np.zeros((360, 640, 3), np.uint8))
    img = cv2.imdecode(np.frombuffer(webp, np.uint8), cv2.IMREAD_COLOR)

    assert img is not None and img.shape[:2] == (360, 640)


async def test_a_hanging_camera_gives_none_within_its_timeout(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    release = threading.Event()
    monkeypatch.setattr(foto_gate, "_grab", lambda url, ms: release.wait(10) and WEBP)
    started = time.monotonic()

    got = await foto_gate.ambil_foto(URL, 0.3)

    took = time.monotonic() - started
    release.set()
    assert got is None
    assert took < 0.3 + 1


async def test_a_failing_camera_gives_none(monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(url: str, ms: int) -> bytes:
        raise OSError("no route")

    monkeypatch.setattr(foto_gate, "_grab", boom)
    assert await foto_gate.ambil_foto(URL, 0.3) is None
    monkeypatch.setattr(foto_gate, "_grab", lambda url, ms: None)
    assert await foto_gate.ambil_foto(URL, 0.3) is None


async def test_a_photo_is_kept_with_its_row(
    db: Sessions, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def grab(url: str, timeout_s: float) -> bytes:
        return WEBP

    monkeypatch.setattr(foto_gate, "ambil_foto", grab)
    visit = uuid.uuid4()

    await foto(db, tmp_path).simpan(visit, "masuk")

    [row] = await rows(db)
    assert (row.visit_id, row.jenis, row.size, row.sent_at) == (visit, "masuk", len(WEBP), None)
    assert row.sha256 == hashlib.sha256(WEBP).hexdigest()
    assert webps(tmp_path) == {Path(row.path): WEBP}
    assert Path(row.path).parent == tmp_path / "foto"


async def test_no_photo_leaves_no_row_and_no_file(
    db: Sessions, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def none(url: str, timeout_s: float) -> None:
        return None

    monkeypatch.setattr(foto_gate, "ambil_foto", none)

    await foto(db, tmp_path).simpan(uuid.uuid4(), "keluar")

    assert await rows(db) == []
    assert webps(tmp_path) == {}


async def test_no_url_takes_nothing(db: Sessions, tmp_path: Path) -> None:
    service = foto(db, tmp_path, url="")

    service.ambil(uuid.uuid4(), "masuk")

    assert service.tasks == set()


async def test_over_the_cap_a_new_photo_is_dropped(
    db: Sessions, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def grab(url: str, timeout_s: float) -> bytes:
        return WEBP

    monkeypatch.setattr(foto_gate, "ambil_foto", grab)
    monkeypatch.setattr(foto_gate, "MAX_UNSENT", 2)
    service = foto(db, tmp_path)

    for _ in range(3):
        await service.simpan(uuid.uuid4(), "masuk")
    assert len(await rows(db)) == 2 and len(webps(tmp_path)) == 2

    monkeypatch.setattr(foto_gate, "MAX_UNSENT", 100)
    monkeypatch.setattr(foto_gate, "MAX_UNSENT_BYTES", 3 * len(WEBP) - 1)
    await service.simpan(uuid.uuid4(), "masuk")
    assert len(await rows(db)) == 2 and len(webps(tmp_path)) == 2


async def test_a_cancelled_photo_leaves_no_half_file(
    db: Sessions, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def grab(url: str, timeout_s: float) -> bytes:
        return WEBP

    written = asyncio.Event()
    real = foto_gate._tulis

    def tulis(path: Path, data: bytes) -> None:
        real(path, data)
        written.set()
        time.sleep(0.2)  # the cancel lands while the write is still in its thread

    monkeypatch.setattr(foto_gate, "ambil_foto", grab)
    monkeypatch.setattr(foto_gate, "_tulis", tulis)
    task = asyncio.create_task(foto(db, tmp_path).simpan(uuid.uuid4(), "masuk"))
    await written.wait()
    task.cancel()

    with pytest.raises(asyncio.CancelledError):
        await task
    assert await rows(db) == [] and webps(tmp_path) == {}


async def test_the_start_sweep(db: Sessions, tmp_path: Path) -> None:
    folder = tmp_path / "foto"
    folder.mkdir()
    old, young, kept = folder / "old.webp", folder / "young.webp", folder / "kept.webp"
    for p in (old, young, kept):
        p.write_bytes(WEBP)
    os.utime(old, (time.time() - 3600, time.time() - 3600))
    os.utime(kept, (time.time() - 3600, time.time() - 3600))
    rows_in = [
        m.GatePhoto(visit_id=uuid.uuid4(), jenis="masuk", sha256="0" * 64, path=str(p), size=1)
        for p in (kept, folder / "gone.webp")
    ]
    async with db() as s, s.begin():
        s.add_all(rows_in)

    await foto(db, tmp_path).sapu()

    assert set(webps(tmp_path)) == {young, kept}
    sent = {Path(r.path).name: r.sent_at is not None for r in await rows(db)}
    assert sent == {"kept.webp": False, "gone.webp": True}


async def test_the_start_sweep_without_a_folder(db: Sessions, tmp_path: Path) -> None:
    await foto(db, tmp_path).sapu()  # no foto dir yet: nothing to do, no error
    await foto_gate.FotoGate(CctvConfig(), db).sapu()


# --- through the lanes: the barrier never waits for the camera ---------------------------------


@pytest.fixture
async def lambat(
    db: Sessions, face_key: bytes, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> AsyncIterator[tuple[Gate, asyncio.Event]]:
    """A gate whose CCTV answers only once the test lets it."""
    monkeypatch.setattr(face_api, "CAPTURE_GAP_S", 0.0)
    async with db() as s, s.begin():
        s.add_all(m.GateSetting(key=k, enabled=True) for k in m.GATE_SWITCHES)
    go = asyncio.Event()

    async def grab(url: str, timeout_s: float) -> bytes:
        await go.wait()
        return WEBP

    monkeypatch.setattr(foto_gate, "ambil_foto", grab)
    cctv = CctvConfig(url=URL, foto_dir=str(tmp_path / "foto"))
    camera = ListSource([])
    svc = Services(
        cfg=CFG.model_copy(update={"cctv": cctv}),
        sessions=db,
        face=Scripted(SCRIPT).engine(),
        cameras=CameraRegistry(lambda _cfg: camera),
        face_key=face_key,
        clock=SeedClock(),
    )
    transport = httpx.ASGITransport(app=create_app(svc))
    async with httpx.AsyncClient(transport=transport, base_url="http://edge") as h:
        yield Gate(h, camera, db), go
    await lanes_api.stop_lanes(svc)


async def test_the_barrier_opens_while_the_photo_is_still_being_taken(
    lambat: tuple[Gate, asyncio.Event],
) -> None:
    gate, go = lambat
    await gate.post("arrive")
    await gate.post("rfid", {"epc": TRUCK_TAG})
    await gate.post("plate", {"plate": "D 8123 ABC"})
    await gate.paper(TRUCK_TAG)
    await gate.until("CHECKLIST")

    passing = await gate.post("checklist", {"apd_ok": True, "qty_ok": True, "notes": NOTE})
    before = await rows(gate.db)
    go.set()
    await gate.post("leave")
    after = await _until_rows(gate, 1)

    assert (passing["state"], passing["barrier"]) == ("PASSING", "open")
    assert before == []
    async with gate.db() as s:
        visit = await s.scalar(select(m.Visit))
    assert visit is not None
    assert [(r.visit_id, r.jenis) for r in after] == [(visit.id, "masuk")]


async def test_gate_out_takes_its_own_photo(lambat: tuple[Gate, asyncio.Event]) -> None:
    gate, go = lambat
    go.set()
    await gate.post("arrive")
    await gate.post("rfid", {"epc": TRUCK_TAG})
    await gate.post("plate", {"plate": "D 8123 ABC"})
    await gate.paper(TRUCK_TAG)
    await gate.until("CHECKLIST")
    await gate.post("checklist", {"apd_ok": True, "qty_ok": True, "notes": NOTE})
    await gate.post("leave")
    async with gate.db() as s:
        visit = await s.scalar(select(m.Visit))
    assert visit is not None

    await at_out(gate, TRUCK_TAG, "D 8123 ABC", "HOLD")
    samples = [{"weight_kg": 8.1, "leak_ok": True}]
    qc = m.QcSampling(visit_id=visit.id, samples=samples, agent_rep_name="Budi", signature_ref="s")
    await record(gate, qc)
    await gate.post("recheck", lane="OUT-1")
    passing = await gate.post("exit-qty", {"qty": 560}, lane="OUT-1")
    await gate.post("leave", lane="OUT-1")  # no loop here: the photo waits no longer
    photos = await _until_rows(gate, 2)

    assert passing["state"] == "PASSING"
    assert sorted((r.visit_id, r.jenis) for r in photos) == [
        (visit.id, "keluar"),
        (visit.id, "masuk"),
    ]


async def _until_rows(gate: Gate, n: int) -> list[m.GatePhoto]:
    deadline = time.monotonic() + 5
    while True:
        got = await rows(gate.db)
        if len(got) >= n or time.monotonic() > deadline:
            return got
        await asyncio.sleep(0.05)

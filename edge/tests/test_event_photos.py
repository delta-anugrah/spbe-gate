"""The CCTV photo of a vehicle no pass knows (spbe_edge/event_photos.py): taken while it stands on
the loop, never in the way of a pass, its own photo or another thread."""

import asyncio
import hashlib
import logging
import os
import subprocess
import sys
import threading
import time
import uuid
from collections.abc import AsyncIterator, Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
import test_cctv_env
from helpers import ListSource, Scripted
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from test_api_lanes import CFG, SCRIPT
from test_foto_gate import URL, WEBP, webps

from spbe_edge import event_photos, events, foto_gate
from spbe_edge.api import lanes as lanes_api
from spbe_edge.api.deps import Services
from spbe_edge.clock import FakeClock
from spbe_edge.config import CctvConfig
from spbe_edge.db import models as m
from spbe_edge.devices.camera import CameraRegistry
from spbe_edge.event_photos import EventPhotos
from spbe_edge.topics import LOOP, LoopState

Sessions = async_sessionmaker[AsyncSession]
START = datetime(2026, 12, 29, 2, tzinfo=UTC)


def idle() -> bool:
    return True


class Camera:
    """The CCTV: counts its grabs; `hold` makes it hang."""

    def __init__(self) -> None:
        self.grabs, self.gives = 0, WEBP
        self.go = threading.Event()
        self.go.set()

    def hold(self) -> None:
        self.go.clear()

    def grab(self, url: str, timeout_ms: int) -> bytes:
        self.grabs += 1
        self.go.wait(30)
        return self.gives


@pytest.fixture
def camera(monkeypatch: pytest.MonkeyPatch) -> Iterator[Camera]:
    c = Camera()
    monkeypatch.setattr(event_photos, "_grab", c.grab)
    yield c
    c.go.set()


@pytest.fixture
async def photos(db: Sessions, tmp_path: Path) -> AsyncIterator[EventPhotos]:
    cfg = CctvConfig(url=URL, timeout_s=0.5, foto_dir=str(tmp_path / "foto"))
    p = EventPhotos(cfg, db, FakeClock(START))
    yield p
    await p.stop()


async def wait(photos: EventPhotos, seconds: float = 2) -> None:
    clock = photos.clock
    assert isinstance(clock, FakeClock)
    await clock.advance(seconds)


async def until(done: Callable[[], bool]) -> None:
    for _ in range(3000):
        if done():
            return
        await asyncio.sleep(0.001)
    raise TimeoutError


async def settled(photos: EventPhotos) -> None:
    await until(lambda: not photos.tasks)


async def passage(db: Sessions, **more: object) -> uuid.UUID:
    data = {"process": "NO", "photo_note": None}
    row = {"code": "PASSAGE", "at": START, "source_id": str(uuid.uuid4()), "data": data} | more
    event = m.SiteEvent(id=uuid.uuid4(), sent_at=START, result="baru", **row)
    async with db() as s, s.begin():
        s.add(event)
    return event.id


async def rows(db: Sessions) -> list[m.EventPhoto]:
    async with db() as s:
        return list(await s.scalars(select(m.EventPhoto)))


async def told(db: Sessions, event: uuid.UUID) -> tuple[int, str | None, bool]:
    async with db() as s:
        row = await s.get(m.SiteEvent, event)
    assert row is not None and row.data["process"] == "NO"
    return row.revision, row.data["photo_note"], row.sent_at is not None


# --- the photo of a passing --------------------------------------------------------------------


async def test_a_grab_becomes_the_passings_photo(
    db: Sessions, photos: EventPhotos, camera: Camera, tmp_path: Path
) -> None:
    grab = photos.at_loop(idle)
    assert grab is not None and camera.grabs == 0  # not before a second look at the lanes
    await wait(photos)
    await settled(photos)
    assert await rows(db) == [] and webps(tmp_path) == {}  # in memory until its passing is known

    event = await passage(db)
    photos.attach(event, grab)
    await settled(photos)

    [row] = await rows(db)
    assert (row.event_id, row.kind, row.size, row.sent_at) == (event, "cctv", len(WEBP), None)
    assert row.sha256 == hashlib.sha256(WEBP).hexdigest()
    assert webps(tmp_path) == {Path(row.path): WEBP}
    assert Path(row.path).parent == tmp_path / "foto-kejadian"  # beside the visits' own
    assert await told(db, event) == (2, "OK", False)  # sent again

    photos.attach(await passage(db), grab)  # once only
    await settled(photos)
    assert len(await rows(db)) == 1


async def test_a_grab_still_running_is_awaited(
    db: Sessions, photos: EventPhotos, camera: Camera
) -> None:
    camera.hold()
    grab, event = photos.at_loop(idle), await passage(db)
    await wait(photos)
    assert grab is not None
    photos.attach(event, grab)
    await asyncio.sleep(0.05)
    camera.go.set()
    await settled(photos)
    assert len(await rows(db)) == 1


async def test_a_passing_with_its_visit_gets_none(
    db: Sessions, photos: EventPhotos, camera: Camera, tmp_path: Path
) -> None:
    grab, event = photos.at_loop(idle), await passage(db, visit_id=uuid.uuid4())
    await wait(photos)
    assert grab is not None
    photos.attach(event, grab)
    await settled(photos)
    assert await rows(db) == [] and webps(tmp_path) == {}
    assert await told(db, event) == (1, None, True)


async def test_an_event_that_is_gone_keeps_no_file(
    db: Sessions, photos: EventPhotos, camera: Camera, tmp_path: Path
) -> None:
    grab = photos.at_loop(idle)
    await wait(photos)
    assert grab is not None
    photos.attach(uuid.uuid4(), grab)
    await settled(photos)
    assert await rows(db) == [] and webps(tmp_path) == {}


async def test_an_unused_grab_is_forgotten(
    db: Sessions, photos: EventPhotos, camera: Camera
) -> None:
    old = photos.at_loop(idle)
    await wait(photos, 601)
    await settled(photos)
    assert old is not None
    photos.attach(await passage(db), old)
    await settled(photos)
    assert await rows(db) == []

    for _ in range(event_photos.HELD + 3):
        photos.at_loop(idle)
        await wait(photos, 6)
        await settled(photos)
    assert len(photos.grabs) == event_photos.HELD


# --- never in the way --------------------------------------------------------------------------


async def test_a_lane_that_is_not_idle_no_grab(photos: EventPhotos, camera: Camera) -> None:
    assert photos.at_loop(lambda: False) is None

    looks = iter([True, False])  # a pass started within the second
    photos.at_loop(lambda: next(looks))
    await wait(photos)
    await settled(photos)
    assert camera.grabs == 0


async def test_two_loop_changes_within_5_seconds_one_grab(
    photos: EventPhotos, camera: Camera
) -> None:
    assert photos.at_loop(idle) is not None
    await wait(photos, 4)
    await settled(photos)
    assert photos.at_loop(idle) is None
    await wait(photos, 2)
    assert photos.at_loop(idle) is not None
    await wait(photos)
    await settled(photos)
    assert camera.grabs == 2


async def test_a_clock_set_back_does_not_stop_the_photos(
    photos: EventPhotos, camera: Camera
) -> None:
    assert photos.at_loop(idle) is not None
    await wait(photos)
    await settled(photos)
    assert isinstance(photos.clock, FakeClock)
    photos.clock._now -= timedelta(hours=1)
    assert photos.at_loop(idle) is not None


async def test_a_grab_has_2_5_seconds_to_open_and_as_many_to_read(
    photos: EventPhotos, monkeypatch: pytest.MonkeyPatch
) -> None:
    asked: list[int] = []
    monkeypatch.setattr(event_photos, "_grab", lambda _url, ms: asked.append(ms))
    photos.at_loop(idle)
    await wait(photos)
    await settled(photos)
    assert asked == [2500]


async def test_a_hanging_camera_holds_up_nothing(
    db: Sessions,
    photos: EventPhotos,
    camera: Camera,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    camera.hold()
    with ThreadPoolExecutor(1) as shared:  # one thread for all: a grab in it would block the rest
        asyncio.get_running_loop().set_default_executor(shared)
        await _beside_a_hanging_camera(db, photos, camera, tmp_path, monkeypatch)
        camera.go.set()


async def _beside_a_hanging_camera(
    db: Sessions,
    photos: EventPhotos,
    camera: Camera,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    grab, event = photos.at_loop(idle), await passage(db)
    await wait(photos)
    await until(lambda: camera.grabs == 1)
    began = time.monotonic()

    await asyncio.gather(*(asyncio.to_thread(time.sleep, 0) for _ in range(40)))
    monkeypatch.setattr(foto_gate, "_grab", lambda url, ms: WEBP)
    visit = foto_gate.FotoGate(CctvConfig(url=URL, foto_dir=str(tmp_path / "foto")), db)
    await visit.simpan(uuid.uuid4(), "masuk")
    assert len(webps(tmp_path / "foto")) == 1
    await wait(photos, 60)
    assert photos.at_loop(idle) is None  # its one thread is busy: nothing queues
    assert grab is not None
    photos.attach(event, grab)
    await asyncio.sleep(0.05)
    await photos.stop()

    assert time.monotonic() - began < 5 and photos.tasks == set()
    assert await rows(db) == [] and not camera.go.is_set()


def test_the_edge_ends_while_the_camera_hangs(tmp_path: Path) -> None:
    code = f"""
import asyncio, time
from spbe_edge import event_photos
from spbe_edge.clock import SystemClock
from spbe_edge.config import CctvConfig
event_photos.WAIT_S = 0
event_photos._grab = lambda url, ms: print("hangs", flush=True) or time.sleep(60)
async def main():
    cfg = CctvConfig(url="rtsp://x", foto_dir={str(tmp_path / "foto")!r})
    p = event_photos.EventPhotos(cfg, None, SystemClock())
    p.at_loop(lambda: True)
    await asyncio.sleep(0.5)
    await p.stop()
asyncio.run(main())
"""
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=20)
    assert (done.returncode, done.stdout) == (0, "hangs\n"), done.stderr


async def test_a_failing_camera_says_its_error_type_only(
    db: Sessions,
    photos: EventPhotos,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG)

    def boom(url: str, timeout_ms: int) -> bytes:
        raise OSError(f"no route to {url}")

    monkeypatch.setattr(event_photos, "_grab", boom)
    grab = photos.at_loop(idle)
    await wait(photos)
    await settled(photos)
    assert grab is not None
    photos.attach(await passage(db), grab)
    await settled(photos)
    assert await rows(db) == []
    assert "OSError" in caplog.text
    assert URL not in caplog.text and "admin" not in caplog.text


@pytest.mark.parametrize("missing", ["url", "foto_dir"])
async def test_off_without_a_camera_or_a_folder(
    db: Sessions, camera: Camera, tmp_path: Path, missing: str
) -> None:
    cfg = CctvConfig(url=URL, foto_dir=str(tmp_path / "foto")).model_copy(update={missing: None})
    photos = EventPhotos(cfg, db, FakeClock(START))
    assert photos.at_loop(idle) is None
    await photos.sweep()


# --- the disk ----------------------------------------------------------------------------------


async def test_store_keeps_file_and_row_and_leaves_the_event(
    db: Sessions, photos: EventPhotos, tmp_path: Path
) -> None:
    event = await passage(db)
    assert await photos.store(event, "plate", WEBP) is True
    [row] = await rows(db)
    assert row.kind == "plate" and webps(tmp_path) == {Path(row.path): WEBP}
    assert await told(db, event) == (1, None, True)


async def test_over_500_mb_unsent_a_photo_is_dropped(
    db: Sessions, photos: EventPhotos, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    big = {"kind": "cctv", "sha256": "0" * 64, "size": 500 * 1024 * 1024}
    async with db() as s, s.begin():
        s.add(m.EventPhoto(event_id=uuid.uuid4(), path="x.webp", **big))
    assert await photos.store(await passage(db), "cctv", WEBP) is False
    assert webps(tmp_path) == {} and "dropped" in caplog.text


async def test_a_full_disk_is_no_photo(
    db: Sessions, photos: EventPhotos, monkeypatch: pytest.MonkeyPatch
) -> None:
    def full(path: Path, data: bytes) -> None:
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(event_photos, "_tulis", full)
    assert await photos.store(await passage(db), "cctv", WEBP) is False
    assert await rows(db) == []


async def test_a_file_that_will_not_go_raises_nothing(
    db: Sessions, photos: EventPhotos, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refused(*_: object, **__: object) -> None:
        raise PermissionError(13, "read only")

    monkeypatch.setattr(event_photos, "_tulis", refused)
    monkeypatch.setattr(Path, "unlink", refused)
    assert await photos.store(await passage(db), "cctv", WEBP) is False


def test_the_release_before_accepts_what_the_installer_wrote(tmp_path: Path) -> None:
    """A rollback keeps edge.env, and every release refuses a key it does not know."""

    class Before(BaseModel, extra="forbid"):  # CctvConfig up to v0.1.54
        url: str = ""
        timeout_s: float = 4.0
        foto_dir: str | None = None

    for folder in ("etc", "cctv"):
        (tmp_path / folder).mkdir()
    (tmp_path / "etc" / "edge.env").write_text("SPBE_CONFIG=x\n")
    (tmp_path / "cctv" / "setelan").write_text("KAMERA_IP=10.43.0.10\n")
    (tmp_path / "cctv" / "kamera-kode").write_text("ABCD1234")
    test_cctv_env.run(tmp_path)
    lines = [
        ln.split("=", 1) for ln in test_cctv_env.edge_env(tmp_path) if ln.startswith("SPBE_CCTV__")
    ]
    cctv = Before(**{key.removeprefix("SPBE_CCTV__").lower(): value for key, value in lines})
    assert cctv.url and cctv.foto_dir
    assert set(CctvConfig.model_fields) == set(Before.model_fields)


async def test_the_sweeps_never_touch_each_others_files(
    db: Sessions, photos: EventPhotos, tmp_path: Path
) -> None:
    ours, visits = tmp_path / "foto-kejadian", tmp_path / "foto"
    hours, days = timedelta(hours=1), timedelta(days=91)
    for folder in (ours, visits):
        folder.mkdir()
        for name, age in (("kept", hours), ("orphan", hours), ("ancient", days)):
            (folder / f"{name}.webp").write_bytes(WEBP)
            then = time.time() - age.total_seconds()
            os.utime(folder / f"{name}.webp", (then, then))
    names = ("kept", "ancient", "gone")
    same = {"sha256": "0" * 64, "size": 1}
    async with db() as s, s.begin():
        for n in names:
            path = {"path": str(ours / f"{n}.webp")}
            s.add(m.EventPhoto(event_id=uuid.uuid4(), kind="cctv", **path, **same))

    await photos.sweep()
    assert set(webps(ours)) == {ours / "kept.webp"}
    assert len(webps(visits)) == 3
    sent = {Path(r.path).stem: r.sent_at is not None for r in await rows(db)}
    assert sent == {"kept": False, "ancient": True, "gone": True}

    await foto_gate.FotoGate(CctvConfig(foto_dir=str(visits)), db).sapu()
    assert webps(visits) == {} and set(webps(ours)) == {ours / "kept.webp"}


# --- beside the lanes --------------------------------------------------------------------------


async def test_start_lanes_takes_it_and_stop_lanes_ends_it(
    db: Sessions, camera: Camera, face_key: bytes, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A vehicle on the loop of idle lanes, through what start_lanes wires."""
    monkeypatch.setattr(event_photos, "WAIT_S", 0.1)
    monkeypatch.setattr(events, "JUDGE_AFTER", timedelta(0))
    monkeypatch.setattr(events, "FLICKER", timedelta(0))
    async with db() as s, s.begin():
        s.add(m.GateSetting(key="event_log", enabled=True))
    cctv = CctvConfig(url=URL, foto_dir=str(tmp_path / "foto"))
    svc = Services(
        cfg=CFG.model_copy(update={"cctv": cctv}),
        sessions=db,
        face=Scripted(SCRIPT).engine(),
        cameras=CameraRegistry(lambda _cfg: ListSource([])),
        face_key=face_key,
    )
    lanes_api.start_lanes(svc)
    try:
        for lane in svc.lanes.values():
            lane.loop_shared = True  # the UJB gate: the loop alone starts no pass
        for state in ("clear", "occupied", "clear"):
            await asyncio.sleep(1.5)
            svc.bus.publish("IN-1", LOOP, LoopState(ts=svc.clock.now(), state=state))
        for _ in range(500):
            if got := await rows(db):
                break
            await asyncio.sleep(0.01)
    finally:
        await lanes_api.stop_lanes(svc)
    assert len(got) == 1 and camera.grabs == 1
    assert (await told(db, got[0].event_id))[1:] == ("OK", False)

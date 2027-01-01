"""The evidence worker (spbe_edge/event_evidence.py): every passing gets its plate and photo from
the recording, a vehicle the loop missed gets a row, and nothing at the gate waits for it."""

import asyncio
import gc
import json
import logging
import os
import shutil
import subprocess
import sys
import uuid
import weakref
from collections.abc import AsyncIterator, Callable, Sequence
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import cv2
import numpy as np
import pytest
import test_events
from sqlalchemy import delete, select, update
from sqlalchemy.exc import InterfaceError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from test_anpr_cameras import add_camera
from test_events import CFG, START, UNKNOWN_EPC, Gate
from test_vehicle_finder import EMPTY, OFF, STAND, T0, Box, at, picture, texture

from spbe_edge import event_evidence, event_pictures, recording
from spbe_edge.clock import FakeClock
from spbe_edge.config import CctvConfig, RecordingConfig
from spbe_edge.db import models as m
from spbe_edge.devices.base import Image
from spbe_edge.event_evidence import EvidenceWorker, _choose, _tidy, merge, plates_in
from spbe_edge.event_photos import EventPhotos
from spbe_edge.event_pictures import best_shots, in_slices, small_pictures, webp
from spbe_edge.events import _id_at, around
from spbe_edge.ids import uuid7
from spbe_edge.passages import Vehicle
from spbe_edge.recording_clips import small_gray
from spbe_edge.vehicle_finder import Blind, Sighting, VehicleFinder
from spbe_edge.vision import onnx
from spbe_edge.vision.anpr.base import PlateBox
from spbe_edge.vision.anpr.pipeline import FrameReading
from spbe_edge.vision.anpr.plate_rules import Plate, normalize
from spbe_edge.vision.road_users import Shares

Sessions = async_sessionmaker[AsyncSession]
CAM, FPS = "ANPR-001", 5
A, B, C = "D 8111 AB", "D 8222 AC", "D 8333 AD"
# in for some seconds before it stands, so that several pictures show its plate
NEARER: list[Box] = [(200, 50, 266, 110), (180, 40, 268, 130), (155, 30, 270, 145)]
WAY_IN = [*NEARER, (130, 20, 270, 160), STAND, *OFF]
BLUE, GREEN, RED = range(3)  # what a drawn truck is painted, and the fake reader's plate for it


def paint(channel: int, seed: int = 2) -> Image:
    truck = texture(seed) // 2
    truck[:, :, channel] += 120
    return truck


def drive(way: Sequence[Box], colour: int = BLUE, stand: int = 5) -> list[Image]:
    truck = paint(colour)
    boxes = [b for box in way for b in ([box] * stand if box == STAND else [box])]
    return [picture(b, truck=truck) for b in boxes]


def road(seconds: int) -> list[Image]:
    return [EMPTY] * seconds


def a_minute(*parts: list[Image], lead: int = 20) -> list[Image]:
    shots = [*road(lead), *(shot for part in parts for shot in part)]
    return shots + road(60 - len(shots))


COMES, GOES = 23, 32  # of a_minute(drive(WAY_IN)): large on the road, the road is back


class Eyes:
    """The plate models: a truck's plate by its paint, and what was looked at."""

    def __init__(self) -> None:
        self.plates: dict[int, str] = {BLUE: A, GREEN: B, RED: C}
        self.looked = 0
        self.broken = False
        self.on_look: Callable[[], None] = lambda: None

    def detect(self, img: Image) -> list[PlateBox]:
        self.looked += 1
        self.on_look()
        if self.broken:
            raise RuntimeError("the model is broken")
        h, w = img.shape[:2]
        return [PlateBox((0, 0, w, min(h, w // 2)), 0.9)]

    def read(self, crop: Image) -> tuple[str, float]:
        mean = crop.reshape(-1, 3).mean(axis=0)
        return self.plates.get(int(np.argmax(mean)), ""), 0.9


class Claude:
    def __init__(self, answer: str | None) -> None:
        self.answer, self.asked = answer, 0

    async def read(self, img: Image) -> tuple[Plate, str] | None:
        self.asked += 1
        plate = normalize(self.answer) if self.answer else None
        return (plate, self.answer or "") if plate else None


class Looker:
    """The road user model: what it says of each picture, the last for all that follow."""

    def __init__(self, *says: Shares) -> None:
        self.says, self.looked = list(says), 0

    def look(self, img: Image) -> Shares:
        self.looked += 1
        return self.says.pop(0) if len(self.says) > 1 else self.says[0]


class Site:
    """The PC: the recording's folder, the recorder's rows, and the worker."""

    def __init__(self, db: Sessions, tmp: Path) -> None:
        self.db, self.tmp = db, tmp
        self.dir = tmp / "rekaman"
        self.clock = FakeClock(at(600))
        self.eyes = Eyes()
        self.claude: Claude | None = None
        self.looker, self.loaded = Looker({}), 0
        self.cfg = CFG.model_copy(
            update={
                "recording": RecordingConfig(dir=str(self.dir), mode="terus", segment_s=60),
                "cctv": CctvConfig(foto_dir=str(tmp / "foto")),
            }
        )
        self.restart()

    def restart(self) -> None:
        photos = EventPhotos(self.cfg.cctv, self.db, self.clock)
        self.worker = EvidenceWorker(
            self.cfg, self.db, self.eyes, self.eyes, self.claude, photos, self.clock, self.load
        )

    def load(self) -> Looker:
        self.loaded += 1
        return self.looker

    def write(self, second: int, shots: Sequence[Image], cam: str = CAM) -> Path:
        """A recording file that starts at this second."""
        piece = self.dir / cam / f"{at(second):%Y%m%dT%H%M%SZ}.mp4"
        piece.parent.mkdir(parents=True, exist_ok=True)
        made = self.tmp / "made.ismv"
        out = cv2.VideoWriter(str(made), cv2.VideoWriter.fourcc(*"mp4v"), FPS, (320, 180))
        for shot in shots:
            for _ in range(FPS):
                out.write(shot)
        out.release()
        shutil.move(made, piece)
        self.written(piece, second + len(shots))
        return piece

    @staticmethod
    def written(piece: Path, second: float) -> None:
        end = (T0 + timedelta(seconds=second)).timestamp()
        os.utime(piece, (end, end))

    def record(self, shots: Sequence[Image], start: int = 0) -> list[Path]:
        """One-minute files."""
        parts = range(0, len(shots), 60)
        return [self.write(start + i, shots[i : i + 60]) for i in parts]

    async def switch(self, on: bool) -> None:
        async with self.db() as s, s.begin():
            await s.merge(m.GateSetting(key="event_log", enabled=on))

    async def alive(self, second: float) -> None:
        async with self.db() as s, s.begin():
            value = (T0 + timedelta(seconds=second)).isoformat()
            await s.merge(m.SyncState(key="events_alive", value=value))

    async def state(self, key: str = "evidence_until") -> Any:
        async with self.db() as s:
            value = await s.scalar(select(m.SyncState.value).where(m.SyncState.key == key))
        return json.loads(value) if value and value[0] == "{" else value

    async def put(self, code: str, start: float, end: float | None = None, **more: Any) -> Any:
        source = more.pop("source", f"test:{uuid.uuid4()}")
        row = m.SiteEvent(
            id=uuid7(),
            code=code,
            at=T0 + timedelta(seconds=start),
            until=None if end is None else T0 + timedelta(seconds=end),
            source_id=source,
            sent_at=T0,
            result="baru",
            **{k: more.pop(k) for k in ("lane", "visit_id", "attempt_id") if k in more},
            data=more,
        )
        async with self.db() as s, s.begin():
            s.add(row)
        return row.id

    async def loop(self, start: float, end: float, **more: Any) -> Any:
        """The recorder's PASSAGE of a vehicle on IN-1 and OUT-1's loop."""
        io = CFG.lanes[0].io
        source = f"pass:loop:{io.module}/{io.loop_input}:{at(int(start)).isoformat()}"
        data = {
            "direction": None, "seen_by": ["loop"], "process": "NO", "opened_by": "NOT_APP",
            "reason": None, "allowed": False, "plate": None, "plate_by": None, "tag_plate": None,
            "photo_note": "WAITING",
        }  # fmt: skip
        return await self.put("PASSAGE", start, end, source=source, **data | more)

    async def raised(self, second: float, plate: str | None = None) -> uuid.UUID:
        """A pass's raise on IN-1, for the truck of that plate; its visit."""
        visit = uuid.uuid4()
        async with self.db() as s, s.begin():
            truck = await s.scalar(select(m.Vehicle).limit(1))
            lane = await s.scalar(select(m.Lane.id).where(m.Lane.code == "IN-1"))
            assert truck is not None and lane is not None
            if plate is not None:
                truck.plate_display, truck.plate_key = plate, plate.replace(" ", "")
            attempt = m.Attempt(
                lane_id=lane, started_at=T0, ended_at=T0, vehicle_id=truck.id if plate else None
            )
            s.add(attempt)
            await s.flush()
        await self.put(
            "BARRIER", second, lane="IN-1", visit_id=visit, attempt_id=attempt.id,
            action="open", which="left", why="PASS", result="ok", refusal=None,
        )  # fmt: skip
        return visit

    async def work(self, steps: int = 40) -> int:
        """Until there is nothing to do; how many files it took."""
        for n in range(steps):
            if not await self.worker.step():
                return n
        raise AssertionError("the worker never rests")

    async def rows(self, code: str = "PASSAGE") -> list[m.SiteEvent]:
        async with self.db() as s:
            q = select(m.SiteEvent).where(m.SiteEvent.code == code).order_by(m.SiteEvent.at)
            return list(await s.scalars(q))

    async def one(self, code: str = "PASSAGE") -> m.SiteEvent:
        rows = await self.rows(code)
        assert len(rows) == 1, [(r.source_id, r.at, r.until, r.data) for r in rows]
        return rows[0]

    async def photos(self) -> list[m.EventPhoto]:
        async with self.db() as s:
            return list(await s.scalars(select(m.EventPhoto)))


@pytest.fixture
async def site(db: Sessions, face_key: bytes, tmp_path: Path) -> AsyncIterator[Site]:
    await add_camera(db, face_key)
    s = Site(db, tmp_path)
    await s.switch(True)
    await s.alive(590)
    await s.put("HOLD", -86400 * 3, hold="X")  # the recorder has run for days
    yield s


# --- the plate and the photo of a loop passing --------------------------------------------------


async def test_a_loop_passing_gets_its_plate_and_its_photo(site: Site) -> None:
    event = await site.loop(COMES + 2, GOES - 1)
    site.record(a_minute(drive(WAY_IN)))
    await site.work()

    row, [photo] = await site.one(), await site.photos()
    assert (row.id, row.revision, row.sent_at, row.result) == (event, 2, None, None)
    assert row.data == {
        "direction": "IN", "seen_by": ["loop", "camera"], "process": "NO", "opened_by": "NOT_APP",
        "reason": None, "allowed": False, "plate": A, "plate_by": "camera", "tag_plate": None,
        "photo_note": "OK",
    }  # fmt: skip
    assert row.lane == "IN-1"  # one loop for two lanes: the way tells which
    assert (photo.event_id, photo.kind) == (event, "plate")
    kept = cv2.imread(photo.path)
    assert kept is not None and kept.shape[1] < 320  # the vehicle, not the whole picture
    assert (row.at, row.until) == (at(COMES + 2), at(GOES - 1))  # the loop's own times


async def test_two_equal_reads_are_enough_and_12_pictures_the_most(site: Site) -> None:
    site.record(a_minute(drive(WAY_IN)))
    await site.work()
    assert site.eyes.looked == 2 and (await site.one()).data["plate"] == A

    site.eyes.looked, site.eyes.plates = 0, {}
    slow: list[Box] = [(200 - 9 * i, 50 - 4 * i, 266, 110 + 6 * i) for i in range(8)]
    site.record(a_minute(drive([*slow, STAND, *OFF])), start=60)
    await site.work()
    assert site.eyes.looked == 12
    second = (await site.rows())[1]
    assert (second.data["plate"], second.data["photo_note"]) == (None, "NO_PLATE")
    assert len(await site.photos()) == 2  # a photo without a plate


async def test_no_picture_is_read_while_a_pass_is_open(site: Site) -> None:
    async def attempt(ended: bool) -> None:
        async with site.db() as s, s.begin():
            lane = await s.scalar(select(m.Lane.id).where(m.Lane.code == "IN-1"))
            s.add(m.Attempt(lane_id=lane, started_at=T0))
            if ended:
                await s.execute(update(m.Attempt).values(ended_at=T0))

    def on_look() -> None:
        if site.eyes.looked == 1:  # from the reader's thread: a pass opens after the first picture
            asyncio.run_coroutine_threadsafe(attempt(ended=False), loop).result(10)

    loop = asyncio.get_running_loop()
    site.eyes.on_look = on_look
    site.record(a_minute(drive(WAY_IN)))
    work = asyncio.create_task(site.work())
    await sleeping(site)
    for _ in range(100):
        await site.clock.advance(1)
        await sleeping(site)
    assert site.eyes.looked == 1 and await site.rows() == []
    async with site.db() as s, s.begin():
        await s.execute(update(m.Attempt).values(ended_at=T0))
    await finish(site, work)
    assert site.eyes.looked == 2

    # a pass that never ends holds the work up for five minutes, once
    site.eyes.on_look, before = lambda: None, site.clock.now()
    await attempt(ended=False)
    site.record(a_minute(drive(WAY_IN)), start=60)
    await finish(site, asyncio.create_task(site.work()))
    assert site.eyes.looked == 4
    assert 299 <= (site.clock.now() - before).total_seconds() <= 303


async def sleeping(site: Site) -> None:
    for _ in range(5000):
        if any(not wake.done() for _, _, wake in site.clock._sleepers):
            return
        await asyncio.sleep(0.001)
    raise TimeoutError


async def finish(site: Site, work: "asyncio.Task[Any]") -> None:
    for _ in range(20000):
        if work.done():
            await work
            return
        if any(not wake.done() for _, _, wake in site.clock._sleepers):
            await site.clock.advance(1)
        await asyncio.sleep(0.001)
    raise TimeoutError


async def test_claude_is_asked_once_when_nothing_was_read_and_100_times_a_day(site: Site) -> None:
    site.eyes.plates, site.claude = {}, Claude(B)
    site.restart()
    site.record(a_minute(drive(WAY_IN)))
    await site.work()
    row = await site.one()
    assert site.claude.asked == 1
    assert (row.data["plate"], row.data["plate_by"], row.data["photo_note"]) == (B, "claude", "OK")

    day, _, count = str(await site.state("evidence_claude")).partition(" ")
    assert (day, count) == ("2026-12-28", "1")
    async with site.db() as s, s.begin():
        await s.merge(m.SyncState(key="evidence_claude", value=f"{day} 100"))
    site.restart()  # a restart does not start the count again
    site.record(a_minute(drive(WAY_IN)), start=60)
    await site.work()
    assert site.claude.asked == 1 and len(await site.rows()) == 2


async def test_claude_failing_is_no_plate(site: Site) -> None:
    class Failing(Claude):
        async def read(self, img: Image) -> tuple[Plate, str] | None:
            raise OSError("https://key@host")

    site.eyes.plates, site.claude = {}, Failing(None)
    site.restart()
    site.record(a_minute(drive(WAY_IN)))
    await site.work()
    assert (await site.one()).data["photo_note"] == "NO_PLATE"


@pytest.mark.parametrize(("says", "plate"), [(C, A), (A, A), (None, A), (B, B)])
async def test_plate_and_tag_differ_both_are_kept_and_claude_checks(
    site: Site, says: str | None, plate: str
) -> None:
    site.claude = Claude(says)
    site.restart()
    await site.loop(COMES, GOES, tag_plate=B, seen_by=["loop", "tag"])
    site.record(a_minute(drive(WAY_IN)))
    await site.work()
    row = await site.one()
    assert site.claude.asked == 1
    assert (row.data["plate"], row.data["tag_plate"]) == (plate, B)
    assert row.data["process"] == "NO"  # no pass: its own marks change nothing


async def test_three_trucks_in_a_minute_are_three_rows(site: Site) -> None:
    trucks = [drive(WAY_IN, c, stand=2) for c in (BLUE, GREEN, RED)]
    gap = road(4)
    site.record(a_minute(trucks[0], gap, trucks[1], gap, trucks[2], lead=10))
    await site.work()
    rows = await site.rows()
    assert [r.data["plate"] for r in rows] == [A, B, C]
    assert {r.data["reason"] for r in rows} <= {"CAMERA_ONLY", "CLOSE_BEHIND"}
    assert len(await site.photos()) == 3


async def test_a_row_is_one_vehicles_alone(site: Site) -> None:
    """No plates to tell them apart: the second is not the first one's passing."""
    site.eyes.plates = {}
    event = await site.loop(12, 18)
    site.record(a_minute(drive(WAY_IN, stand=2), road(6), drive(WAY_IN, GREEN, stand=2), lead=10))
    await site.work()
    first, second = await site.rows()
    assert (first.id, first.revision) == (event, 2)
    assert second.data["seen_by"] == ["camera"]


async def test_a_vehicle_the_loop_missed_gets_a_row(site: Site) -> None:
    site.record(a_minute(drive(WAY_IN[::-1])))
    await site.work()
    row = await site.one()
    assert (row.lane, row.visit_id, row.revision) == ("OUT-1", None, 1)
    assert row.data == {
        "direction": "OUT", "seen_by": ["camera"], "process": "UNKNOWN", "opened_by": "NOT_APP",
        "reason": "CAMERA_ONLY", "allowed": False, "plate": A, "plate_by": "camera",
        "tag_plate": None, "photo_note": "OK",
    }  # fmt: skip


# --- which file when ---------------------------------------------------------------------------


async def test_a_file_still_written_waits_and_is_read_once(site: Site) -> None:
    piece = site.record(a_minute(drive(WAY_IN)))[0]
    site.written(piece, 590)  # 10 s ago
    assert await site.work() == 0 and await site.rows() == []
    site.write(60, road(60))
    assert await site.work() == 2 and await site.work() == 0
    await site.one()


async def test_a_corrupt_file_is_noted_and_passed(
    site: Site, caplog: pytest.LogCaptureFixture
) -> None:
    broken = site.write(0, road(60))
    broken.write_bytes(b"cut short")
    site.written(broken, 60)
    site.record(a_minute(drive(WAY_IN)), start=60)
    assert await site.work() == 2
    await site.one()
    assert f"{broken.name}: unreadable" in caplog.text
    site.restart()
    assert await site.work() == 0
    [[_, until]] = (await site.state())["done"][CAM]
    assert at(110) < datetime.fromisoformat(until) <= at(120)


async def test_a_backlog_goes_newest_first(site: Site, monkeypatch: pytest.MonkeyPatch) -> None:
    """24 hours of files: the last two in order, then older blocks, the newest block first; a new
    file comes before any older than two hours."""
    read: list[int] = []

    async def scan(piece: Path, idle: object) -> tuple[list[Any], float]:
        start = datetime.strptime(piece.stem, "%Y%m%dT%H%M%SZ").replace(tzinfo=UTC)
        read.append(round((start - T0).total_seconds() / 600))
        grey = cv2.cvtColor(EMPTY, cv2.COLOR_BGR2GRAY)
        return [(start + timedelta(seconds=i), grey) for i in range(0, 600, 5)], 1.0

    monkeypatch.setattr(event_evidence, "small_pictures", scan)

    def file(n: int) -> None:
        piece = site.dir / CAM / f"{at(600 * n):%Y%m%dT%H%M%SZ}.mp4"
        piece.parent.mkdir(parents=True, exist_ok=True)
        piece.write_bytes(b"x")
        site.written(piece, 600 * (n + 1))

    for n in range(-144, 0):
        file(n)
    first = list[int]()
    for _ in range(20):
        assert await site.worker.step()
    first, read[:] = read[:], []
    # one file before the block, so that the road is known; then the block in order
    assert first[:12] == list(range(-12, 0)) and first[12] < first[13] < -12
    file(0)
    site.clock = site.worker.clock = FakeClock(at(1300))
    await site.alive(1290)
    assert await site.worker.step()
    assert read == [0]  # on with the finder that read the file before it
    await site.work(400)
    assert set(first) | set(read) == set(range(-144, 1))
    blocks = [n for n in [*first, *read] if n < -12]
    assert blocks.index(-140) > blocks.index(-30)


async def test_a_row_waits_for_the_recorder(site: Site) -> None:
    """The recorder may still write the loop's own passing: a second row would double it."""
    site.record(a_minute(drive(WAY_IN)))
    await site.alive(70)
    assert await site.work() == 0 and await site.rows() == []
    event = await site.loop(COMES, GOES)
    await site.alive(130)
    await site.work()
    assert (await site.one()).id == event


async def test_what_was_not_recorded_by_the_recorder_is_left_alone(site: Site) -> None:
    """Switched off, and before it was ever on: nobody asked for these passings."""
    site.record(a_minute(drive(WAY_IN)))
    async with site.db() as s, s.begin():
        await s.execute(update(m.SiteEvent).values(at=at(100)))  # its first row ever
    assert await site.work() == 0
    async with site.db() as s, s.begin():
        await s.execute(update(m.SiteEvent).values(at=at(-86400)))
        await s.execute(delete(m.SyncState).where(m.SyncState.key == "evidence_until"))
    await site.put("SYSTEM", -10, 100, source="off:x", what="EDGE_GAP", count=1)
    site.restart()
    assert await site.work() == 0 and await site.rows() == []


async def test_switched_off_only_the_switch_is_asked(site: Site) -> None:
    site.record(a_minute(drive(WAY_IN)))
    await site.switch(False)
    await asyncio.wait_for(site.worker.run(), 5)
    assert await site.rows() == [] and await site.state() is None


@pytest.mark.parametrize("comes", [40, 49, 54, 57])  # gone, just gone, or there as the file ends
async def test_a_truck_at_the_end_of_a_file_and_a_restart_is_one(site: Site, comes: int) -> None:
    truck = drive(
        WAY_IN[3:6] if comes == 57 else WAY_IN, GREEN, stand=1 if comes == 57 else 5
    )  # 57: the last seconds
    site.record(LEAD + road(comes) + truck + road(130 - comes - len(truck)))
    event = await site.loop(60 + comes + 3, 60 + comes + 11)
    assert await site.worker.step() and await site.worker.step()
    site.restart()
    await site.work()
    first, second = await site.rows()
    assert (first.data["plate"], second.data["plate"]) == (A, B)
    assert (second.id, second.revision) == (event, 2)


async def test_a_truck_between_two_blocks_of_the_backlog_is_one(site: Site) -> None:
    """The later block is read first, and takes only what ends in it."""
    begin = 3600 - 180  # the block ends 180 s on, at 06:00
    site.record(LEAD + road(94) + drive(WAY_IN, GREEN, stand=30) + road(60), start=begin)
    site.record(a_minute(drive(WAY_IN, RED)), start=begin + 300)
    site.clock = site.worker.clock = FakeClock(at(3600 * 4))
    await site.alive(3600 * 4)
    await site.work()
    assert [r.data["plate"] for r in await site.rows()] == [A, B, C]
    assert len((await site.state())["done"][CAM]) == 1


# --- broken things -----------------------------------------------------------------------------


async def test_a_model_that_always_raises_is_no_plate(
    site: Site, caplog: pytest.LogCaptureFixture
) -> None:
    site.eyes.broken = True
    await site.loop(COMES, GOES)
    site.record(a_minute(drive(WAY_IN)))
    await site.work()
    assert (await site.one()).data["photo_note"] == "NO_PLATE"
    assert "RuntimeError" in caplog.text


async def test_a_worker_that_fails_starts_again_and_never_stops_the_recording(
    site: Site, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    monkeypatch.setattr(event_evidence, "AGAIN_S", 0.001)
    tried: list[int] = []
    loop = asyncio.get_running_loop()
    three = asyncio.Event()

    def load(*_: object) -> None:
        tried.append(1)
        if len(tried) == 3:
            loop.call_soon_threadsafe(three.set)
        raise ValueError(f"about {A}")

    monkeypatch.setattr(event_evidence, "load_anpr", load)
    async with asyncio.TaskGroup() as tasks:
        evidence = tasks.create_task(event_evidence.serve(site.cfg, site.db, recording.EDGE))
        recorder = tasks.create_task(three.wait())  # beside it in one group, as in recording.serve
        await recorder
        evidence.cancel()
    assert "ValueError" in caplog.text and A not in caplog.text


async def test_without_a_recording_there_is_no_worker(site: Site) -> None:
    rec = site.cfg.recording.model_copy(update={"dir": None})
    cfg = site.cfg.model_copy(update={"recording": rec})
    await asyncio.wait_for(event_evidence.serve(cfg, site.db, recording.EDGE), 5)


async def test_a_recording_of_movement_only_has_no_worker_and_says_so(
    site: Site, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """Once at the start, and once each time the switch goes on."""
    monkeypatch.setattr(event_evidence, "AGAIN_S", 0.001)
    monkeypatch.setattr(event_evidence, "load_anpr", lambda *_: pytest.fail("models loaded"))
    rec = site.cfg.recording.model_copy(update={"mode": "gerakan"})
    cfg = site.cfg.model_copy(update={"recording": rec})

    def said() -> int:
        return sum("SPBE_RECORDING__MODE=terus" in line for line in caplog.messages)

    await site.switch(False)
    task = asyncio.create_task(event_evidence.serve(cfg, site.db, recording.EDGE))
    await asyncio.sleep(0.2)
    assert said() == 0
    for times in (1, 2):
        await site.switch(True)
        await asyncio.sleep(0.2)
        assert said() == times and not task.done()
        await site.switch(False)
        await asyncio.sleep(0.2)
    task.cancel()


async def test_the_models_are_freed_with_the_switch(
    site: Site, monkeypatch: pytest.MonkeyPatch
) -> None:
    models: list[weakref.ref[Eyes]] = []

    def load(*_: object) -> tuple[Eyes, Eyes]:
        eyes = Eyes(), Eyes()
        models.extend(map(weakref.ref, eyes))
        return eyes

    async def run(self: EvidenceWorker) -> None:
        await site.switch(False)

    monkeypatch.setattr(onnx, "THREADS", onnx.THREADS)  # put back afterwards
    monkeypatch.setattr(event_evidence, "load_anpr", load)
    monkeypatch.setattr(EvidenceWorker, "run", run)
    before = cv2.getNumThreads()
    task = asyncio.create_task(event_evidence.serve(site.cfg, site.db, recording.EDGE))
    await asyncio.sleep(0.3)
    cv2.setNumThreads(before)
    gc.collect()
    assert [model() for model in models] == [None, None] and not task.done()
    task.cancel()


async def test_models_load_only_with_the_switch_on(
    site: Site, monkeypatch: pytest.MonkeyPatch
) -> None:
    loaded: list[int] = []
    monkeypatch.setattr(event_evidence, "AGAIN_S", 0.001)
    monkeypatch.setattr(event_evidence, "load_anpr", lambda *_: loaded.append(1))
    await site.switch(False)
    task = asyncio.create_task(event_evidence.serve(site.cfg, site.db, recording.EDGE))
    await asyncio.sleep(0.1)
    assert not loaded and not task.done()
    task.cancel()


async def test_its_models_use_one_thread_so_a_gate_read_keeps_a_core(
    site: Site, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(onnx, "THREADS", onnx.THREADS)  # put back afterwards
    before, loaded = cv2.getNumThreads(), asyncio.Event()
    seen: list[tuple[int, int]] = []
    loop = asyncio.get_running_loop()

    def load(*_: object) -> None:
        seen.append((onnx.THREADS, cv2.getNumThreads()))
        loop.call_soon_threadsafe(loaded.set)
        raise ValueError

    monkeypatch.setattr(event_evidence, "load_anpr", load)
    task = asyncio.create_task(event_evidence.serve(site.cfg, site.db, recording.EDGE))
    try:
        await asyncio.wait_for(loaded.wait(), 5)
    finally:
        task.cancel()
        cv2.setNumThreads(before)
    assert seen == [(1, 1)]


async def test_stopped_in_a_file_it_is_done_again_with_one_row_and_one_photo(
    site: Site, monkeypatch: pytest.MonkeyPatch
) -> None:
    """At the worst place: the first truck done, the second's photo stored and its row not."""
    event = await site.loop(COMES, GOES)
    second = drive(WAY_IN, GREEN)
    site.record(a_minute(drive(WAY_IN), road(6), second))
    second_event = await site.loop(COMES + 18, GOES + 18)
    keep, calls = site.worker._keep, []

    async def dies(*args: Any, **more: Any) -> Any:
        calls.append(1)
        kept = await keep(*args, **more)
        if len(calls) == 2:
            raise asyncio.CancelledError
        return kept

    monkeypatch.setattr(site.worker, "_keep", dies)
    with pytest.raises(asyncio.CancelledError):
        await site.work()
    assert len(await site.photos()) == 2
    site.restart()
    site.eyes.looked = 0
    await site.work()
    assert site.eyes.looked == 2  # the first truck is not read again
    rows = await site.rows()
    assert [(r.id, r.revision, r.data["plate"]) for r in rows] == [
        (event, 2, A), (second_event, 2, B),
    ]  # fmt: skip
    assert sorted(p.event_id for p in await site.photos()) == sorted([event, second_event])


async def test_a_restart_makes_no_second_row_of_a_camera_passing(site: Site) -> None:
    site.record(a_minute(drive(WAY_IN)))
    await site.work()
    async with (
        site.db() as s,
        s.begin(),
    ):  # as if the worker stopped before it said the file is done
        await s.execute(delete(m.SyncState).where(m.SyncState.key == "evidence_until"))
    site.restart()
    await site.work()
    assert (await site.one()).revision == 1 and len(await site.photos()) == 1


# --- two processes, one row --------------------------------------------------------------------


async def test_the_cctv_photo_and_the_plate_keep_each_others_work(site: Site) -> None:
    """The edge writes photo_note OK on the row while the worker reads the recording."""
    event = await site.loop(COMES, GOES)
    site.eyes.plates = {}
    edge = EventPhotos(site.cfg.cctv, site.db, site.clock)
    loop = asyncio.get_running_loop()

    def on_look() -> None:
        if site.eyes.looked == 1:
            kept = edge._keep(event, "cctv", b"webp", tell=True)
            assert asyncio.run_coroutine_threadsafe(kept, loop).result(10)

    site.eyes.on_look = on_look
    site.record(a_minute(drive(WAY_IN)))
    await site.work()
    row = await site.one()
    assert (row.revision, row.data["direction"], row.data["photo_note"]) == (3, "IN", "OK")
    assert sorted(p.kind for p in await site.photos()) == ["cctv", "plate"]


async def test_the_worker_waits_for_the_row_and_reads_it_again(site: Site) -> None:
    event = await site.loop(COMES, GOES)
    site.record(a_minute(drive(WAY_IN)))
    async with site.db() as s, s.begin():
        row = await s.get(m.SiteEvent, event, with_for_update=True)
        assert row is not None
        work = asyncio.create_task(site.work())
        await asyncio.sleep(1)
        assert not work.done()
        row.data, row.revision = {**row.data, "photo_note": "OK", "tag_plate": A}, 2
    await work
    row = await site.one()
    assert (row.revision, row.data["plate"], row.data["tag_plate"]) == (3, A, A)


# --- the verdict -------------------------------------------------------------------------------


async def judged(site: Site) -> tuple[Any, ...]:
    site.record(a_minute(drive(WAY_IN)))
    await site.work()
    d = (await site.one()).data
    return d["process"], d["opened_by"], d["reason"], d["plate"]


async def test_another_trucks_plate_on_a_pass_is_told(site: Site) -> None:
    visit = await site.raised(COMES, B)
    await site.loop(COMES + 2, GOES, process="YES", opened_by="PASS", visit_id=visit)
    assert await judged(site) == ("UNKNOWN", "PASS", "PLATE_DIFFERS", A)


async def test_the_passes_own_plate_keeps_it(site: Site) -> None:
    visit = await site.raised(COMES, A)
    await site.loop(COMES + 2, GOES, process="YES", opened_by="PASS")
    assert await judged(site) == ("YES", "PASS", None, A)
    assert (await site.one()).visit_id == visit


@pytest.mark.parametrize("reason", ["EDGE_GAP", "TURNED_BACK", "CLOSE_BEHIND"])
async def test_unknown_never_becomes_an_accusation(site: Site, reason: str) -> None:
    await site.loop(COMES, GOES, process="UNKNOWN", opened_by="UNKNOWN", reason=reason)
    assert await judged(site) == ("UNKNOWN", "UNKNOWN", reason, A)


async def test_yes_without_its_raise_stays(site: Site) -> None:
    await site.loop(COMES, GOES, process="YES", opened_by="EMERGENCY")
    assert await judged(site) == ("YES", "EMERGENCY", None, A)


async def test_a_camera_passing_takes_its_pass(site: Site) -> None:
    visit = await site.raised(COMES + 2, A)
    assert await judged(site) == ("YES", "PASS", None, A)
    assert (await site.one()).visit_id == visit


async def test_a_pass_a_later_row_has_is_not_taken_again(site: Site) -> None:
    visit = await site.raised(COMES + 2)
    await site.loop(300, 310, process="YES", opened_by="PASS", visit_id=visit)
    site.record(a_minute(drive(WAY_IN)))
    await site.work()
    first = (await site.rows())[0]
    assert (first.data["process"], first.data["reason"]) == ("UNKNOWN", "CAMERA_ONLY")


async def test_palang_darurat_is_told_of_a_camera_passing(site: Site) -> None:
    data: dict[str, Any] = {"action": "open", "why": "EMERGENCY", "result": "ok"}
    await site.put("BARRIER", -300, lane="IN-1", which=None, refusal=None, **data)
    assert await judged(site) == ("UNKNOWN", "EMERGENCY", "CAMERA_ONLY", A)


# --- no vehicle, no recording ------------------------------------------------------------------


LEAD = a_minute(drive(WAY_IN))  # the road is proven by a first truck


async def test_a_loop_passing_with_no_vehicle_is_none(site: Site) -> None:
    site.record(LEAD + road(120))
    await site.loop(100, 105, checking=True)
    yes = await site.loop(140, 145, process="YES", opened_by="PASS")
    await site.work()
    rows = {r.id: r for r in await site.rows()}
    no = next(r for r in rows.values() if r.at == at(100))
    assert (no.data["process"], no.data["reason"]) == ("UNKNOWN", "NO_VEHICLE")
    assert "checking" not in no.data and site.loaded == 0
    assert (no.revision, no.data["photo_note"]) == (2, "NO_PLATE")
    assert (rows[yes].data["process"], rows[yes].data["photo_note"]) == ("YES", "NO_PLATE")


async def test_a_cctv_photo_does_not_hide_that_nobody_came(site: Site) -> None:
    site.record(LEAD + road(60))
    await site.loop(90, 95, photo_note="OK", checking=True)
    await site.work()
    row = (await site.rows())[1]
    assert (row.data["reason"], row.data["photo_note"]) == ("NO_VEHICLE", "OK")


async def test_a_read_plate_or_tag_without_a_vehicle_turned_back(site: Site) -> None:
    site.record(LEAD + road(60))
    await site.loop(90, 95, seen_by=["loop", "tag"], tag_plate=A)
    await site.work()
    assert (await site.rows())[1].data["reason"] == "TURNED_BACK"


SOMEONE = [picture((100, 20, 215, 180), truck=paint(RED, 5))]  # too little of a truck: UNCLEAR
MOVES = [picture((x, 20, x + 115, 180), truck=paint(RED, 5)) for x in (100, 80) * 6]
TRUCK: Shares = {"VEHICLE": 0.7, "PERSON": 0.1}


@pytest.mark.parametrize(
    ("says", "want", "looked"),
    [
        ([{"PERSON": 0.6}], ("UNKNOWN", "NO_VEHICLE"), 4),
        ([{"PERSON": 0.6, "VEHICLE": 0.03}], ("UNKNOWN", "NO_VEHICLE"), 4),  # one far behind
        ([{"MOTORCYCLE": 0.6, "PERSON": 0.3}], ("UNKNOWN", "MOTORCYCLE"), 4),
        ([TRUCK], ("NO", None), 1),
        ([{"PERSON": 0.6}, {}, TRUCK], ("NO", None), 3),
        ([{}], ("UNKNOWN", "NOT_SEEN"), 4),
        ([{"PERSON": 0.1}], ("UNKNOWN", "NOT_SEEN"), 4),  # something else is there too
        ([{"PERSON": 0.6}, {}], ("UNKNOWN", "NOT_SEEN"), 4),
    ],
)
async def test_a_thing_at_the_loop_is_looked_at_once(
    site: Site, says: list[Shares], want: tuple[str, str | None], looked: int
) -> None:
    site.looker = Looker(*says)
    site.record(LEAD + road(20) + MOVES + road(88))
    event = await site.loop(81, 91, checking=True, photo_note="OK")
    await site.work()
    await site.worker.step()
    row = next(r for r in await site.rows() if r.id == event)
    assert (row.data["process"], row.data["reason"], row.revision) == (*want, 2)
    assert "checking" not in row.data and row.sent_at is None
    assert (site.looker.looked, site.loaded) == (looked, 1)
    assert ("camera" in row.data["seen_by"]) == (want[0] == "NO")


async def test_a_look_that_fails_is_not_sure_and_stops_nothing(
    site: Site, monkeypatch: pytest.MonkeyPatch
) -> None:
    def missing() -> Looker:
        raise FileNotFoundError

    monkeypatch.setattr(site, "load", missing)
    site.restart()
    site.record(LEAD + road(20) + MOVES + road(88))
    event = await site.loop(81, 91, checking=True)
    await site.work()
    row = next(r for r in await site.rows() if r.id == event)
    assert (row.data["process"], row.data["reason"]) == ("UNKNOWN", "NOT_SEEN")


async def test_slow_looks_end_early(site: Site, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(event_evidence, "LOOK_S", 0.0)
    site.looker = Looker({"PERSON": 0.6})
    site.record(LEAD + road(20) + MOVES + road(88))
    event = await site.loop(81, 91, checking=True)
    await site.work()
    assert site.looker.looked == 1
    row = next(r for r in await site.rows() if r.id == event)
    assert row.data["reason"] == "NOT_SEEN"  # a person in one picture is not enough


async def test_a_vehicle_found_later_takes_not_seen_back(site: Site) -> None:
    await site.loop(COMES + 2, GOES - 1, process="UNKNOWN", reason="NOT_SEEN")
    site.record(a_minute(drive(WAY_IN)))
    await site.work()
    row = await site.one()
    assert (row.data["process"], row.data["reason"], row.data["plate"]) == ("NO", None, A)


def test_the_pictures_with_the_most_to_see_and_not_of_one_moment() -> None:
    def blind(*looks: tuple[int, float]) -> Blind:
        seen = tuple((at(t), size) for t, size in looks)
        return Blind(seen[0][0], seen[-1][0], "UNCLEAR", seen)

    span = blind(*((t, t / 100) for t in range(10, 30)))
    assert _choose([span], at(12), at(20)) == [(at(t), t / 100) for t in (22, 20, 18, 16)]
    assert [t for t, _ in _choose([blind((40, 0.3), (41, 0.4))], at(12), at(20))] == [at(41)]


@pytest.mark.parametrize("why", ["person", "pause", "cut", "unproved"])
async def test_a_blind_span_never_says_no_vehicle(site: Site, why: str) -> None:
    person = SOMEONE * 5
    if why == "person":
        site.record(LEAD + road(20) + person + road(95))
    elif why == "pause":
        site.write(0, LEAD)
        site.write(60, road(20))
        site.write(95, road(85))
    elif why == "cut":  # the last file, damaged after 15 s: nothing says so but where it ended
        site.write(0, LEAD)
        last = site.write(60, road(60))
        data = last.read_bytes()
        last.write_bytes(data[: len(data) // 4])
        site.written(last, 120)
    else:
        site.record(road(180))
    event = await site.loop(82, 87, checking=True)
    await site.work()
    site.clock = site.worker.clock = FakeClock(at(3700))
    await site.alive(3690)
    await site.work()
    row = next(r for r in await site.rows() if r.id == event)
    said = row.data["process"], row.data["reason"], row.data["photo_note"]
    assert said == ("UNKNOWN", "NOT_SEEN", "NO_PLATE")
    assert site.loaded == (why == "person")


async def test_no_recording_for_an_hour_closes_the_row_and_says_so_once(site: Site) -> None:
    site.record(LEAD)
    event = await site.loop(1000, 1010)
    await site.alive(1100)
    site.clock = site.worker.clock = FakeClock(at(3600 + 1005))
    await site.work()
    assert (await site.rows())[1].data["photo_note"] == "WAITING"
    await site.clock.advance(10)
    await site.work()
    await site.work()
    row = next(r for r in await site.rows() if r.id == event)
    assert (row.data["photo_note"], row.data["process"]) == ("NO_RECORDING", "NO")
    gap = await site.one("SYSTEM")
    assert (gap.at, gap.until, gap.revision) == (at(60), None, 1)
    assert gap.data == {"what": "RECORDING_MISSING", "count": 1}

    site.write(5000, road(60))  # it is back
    site.restart()
    await site.alive(5200)
    site.clock = site.worker.clock = FakeClock(at(5210))
    await site.work()
    gap = await site.one("SYSTEM")
    assert (gap.until, gap.revision) == (at(5000), 2)


async def test_a_file_the_disk_limit_took_leaves_no_row_waiting(site: Site) -> None:
    for piece in site.record(LEAD + road(120)):
        piece.unlink()
    site.write(180, road(60))
    await site.loop(COMES, GOES)
    site.clock = site.worker.clock = FakeClock(at(3700))
    await site.alive(3690)
    await site.work()
    assert (await site.one()).data["photo_note"] == "NO_RECORDING"


async def test_a_row_read_past_before_a_restart_does_not_wait_forever(site: Site) -> None:
    site.record(LEAD + road(60))
    await site.work()
    site.restart()
    await site.loop(90, 95)  # its judgement came very late
    await site.work()
    site.clock = site.worker.clock = FakeClock(at(3700))
    await site.work()
    assert (await site.rows())[1].data["photo_note"] == "NO_PLATE"


async def test_a_truck_in_view_when_the_recording_stops_is_told(site: Site) -> None:
    site.record(LEAD + road(20) + drive(WAY_IN, GREEN)[:6])  # it stands there at the end
    await site.work()
    assert len(await site.rows()) == 1
    site.clock = site.worker.clock = FakeClock(at(3800))
    await site.alive(3790)
    await site.work()
    last = (await site.rows())[1]
    assert (last.data["plate"], last.data["direction"]) == (B, None)


# --- one vehicle or two ------------------------------------------------------------------------


async def test_a_truck_cut_by_a_pause_is_one(site: Site) -> None:
    way = drive(WAY_IN, GREEN, stand=30)
    site.write(0, LEAD)
    site.write(60, road(10) + way[:15])
    site.write(95, way[15:] + road(30))
    await site.work()
    first, second = await site.rows()
    assert (first.data["plate"], second.data["plate"]) == (A, B)
    assert second.at < at(85) < at(95) < (second.until or T0)


async def second_camera(site: Site) -> None:
    async with site.db() as s, s.begin():
        lane = await s.scalar(select(m.Lane.id).where(m.Lane.code == "OUT-1"))
        assert lane is not None
        s.add(
            m.AnprCamera(
                id=uuid.uuid4(), code="ANPR-002", name="Plat OUT-1", lane_id=lane,
                host="192.168.1.65", port=554, username="admin", channel=101,
            )
        )  # fmt: skip


async def test_a_camera_without_a_recording_stops_nothing(site: Site) -> None:
    await second_camera(site)
    site.record(a_minute(drive(WAY_IN)))
    assert await site.work() == 1


async def test_two_cameras_on_one_portal_make_one_row(
    site: Site,
) -> None:
    await second_camera(site)
    site.record(a_minute(drive(WAY_IN)))
    site.write(2, a_minute(drive(WAY_IN)), cam="ANPR-002")
    await site.work()
    await site.one()


def test_a_way_is_taken_back_from_two_trucks_close_together_in_coarse_pictures() -> None:
    first, second, third = sighting(0, 10, "OUT"), sighting(12, 20, "IN"), sighting(30, 40, "IN")
    a, b, c = _tidy([first, second, third], None, coarse=True)
    assert isinstance(a, Sighting) and isinstance(b, Sighting)
    assert (a.direction, b.direction, c) == (None, None, third)
    assert a.also == (at(-6), at(0)) and b.also == (at(20), at(23))
    assert _tidy([first, second], None, coarse=False) == [first, second]
    [alone] = _tidy([second], first, coarse=True)  # the first came with an earlier file
    assert isinstance(alone, Sighting) and alone.direction is None


@pytest.mark.parametrize(("pause", "trucks"), [(60, 1), (600, 2)])
def test_a_truck_in_view_before_and_after_a_pause(pause: int, trucks: int) -> None:
    before, after = sighting(0, 10), sighting(10 + pause, 20 + pause, "OUT")
    found = _tidy([Blind(at(10), at(10 + pause), "GAP"), before, after], None, coarse=False)
    seen = [f for f in found if isinstance(f, Sighting)]
    assert len(seen) == trucks
    if trucks == 1:
        assert (seen[0].start, seen[0].end, seen[0].direction) == (at(0), at(80), "OUT")


def sighting(a: float, b: float, direction: Any = None) -> Sighting:
    return Sighting(at(int(a)), at(int(b)), direction, at(int(a)), at(int(b)), False)


def passage(start: int, end: int, **data: Any) -> m.SiteEvent:
    data = {"plate": None, "tag_plate": None, "direction": None} | data
    return m.SiteEvent(id=uuid7(), code="PASSAGE", at=at(start), until=at(end), data=data)


def test_merge_takes_the_passing_at_that_time_or_within_20_seconds() -> None:
    near, far = passage(0, 10), passage(100, 110)
    assert merge([near, far], sighting(30, 40), A) is near
    assert merge([near, far], sighting(31, 40), A) is None
    assert merge([near, far], sighting(80, 105), None) is far


def test_merge_never_joins_different_plates_and_prefers_the_same_one() -> None:
    first, second = passage(0, 30, plate=A), passage(25, 40, tag_plate=B)
    assert merge([first, second], sighting(5, 30), B) is second
    assert merge([first], sighting(5, 30), B) is None
    assert merge([first, second], sighting(26, 40), A) is first
    # a tag only near by is another truck's; on the loop at the same time both are kept
    assert merge([passage(0, 10, tag_plate=A)], sighting(15, 20), B) is None
    both = passage(0, 10, tag_plate=A)
    assert merge([both], sighting(5, 12), B) is both


def test_merge_keeps_two_ways_apart_unless_at_the_same_time() -> None:
    row = passage(0, 10, direction="IN")
    assert merge([row], sighting(15, 20, "OUT"), None) is None
    assert merge([row], sighting(5, 20, "OUT"), None) is row


def reads(*plates: tuple[int, str]) -> list[Any]:
    img = np.zeros((9, 16, 3), np.uint8)
    out = []
    for window, text in plates:
        plate = normalize(text)
        assert plate is not None
        out.append((window, FrameReading(plate, 0.9, text, PlateBox((0, 0, 4, 2), 0.9)), img))
    return out


@pytest.mark.parametrize(
    ("seen", "want"),
    [
        ([], []),
        ([(0, A)], [A]),  # three of six leaving trucks had one readable picture
        ([(0, A), (0, B), (0, A)], [A]),
        ([(0, A), (0, B)], []),  # one read each: a guess
        ([(0, A), (0, A), (1, B)], [A, B]),  # the window at the other end: another truck
        ([(0, A), (0, A), (1, "D 8111 AY")], [A]),  # one letter off is a misread
        ([(0, A), (0, A), (0, "D 8111 A")], [A]),  # cut short
        ([(0, "D 8444 AH"), (0, "D 8444 AW")], ["D 8444 AH"]),  # the OCR's known weakness
        ([(0, A), (0, A), (0, B), (0, B)], [A, B]),
    ],
)
def test_the_plates_of_a_sighting(seen: list[tuple[int, str]], want: list[str]) -> None:
    assert [car.plate for car in plates_in(reads(*seen))] == want


async def test_two_plates_in_one_sighting_are_two_rows(
    site: Site, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def read(*_: object) -> list[Any]:
        return plates_in(reads((0, A), (0, A), (1, B), (1, B)))

    monkeypatch.setattr(site.worker, "_look", read)
    event = await site.loop(COMES, GOES, tag_plate=B, seen_by=["loop", "tag"])
    site.record(a_minute(drive(WAY_IN)))
    await site.work()
    rows = await site.rows()
    assert sorted((r.data["plate"], r.id == event) for r in rows) == [(A, False), (B, True)]


@pytest.mark.parametrize("restart", [False, True])
async def test_two_plates_done_again_after_the_first_row_are_two_rows(
    site: Site, monkeypatch: pytest.MonkeyPatch, restart: bool
) -> None:
    async def read(*_: object) -> list[Any]:
        return plates_in(reads((0, A), (0, A), (1, B), (1, B)))

    real, calls = EvidenceWorker._write, []

    async def fails(self: EvidenceWorker, *args: Any) -> str:
        calls.append(1)
        if len(calls) == 2:
            raise asyncio.CancelledError if restart else RuntimeError
        return await real(self, *args)

    monkeypatch.setattr(EvidenceWorker, "_look", read)
    monkeypatch.setattr(EvidenceWorker, "_write", fails)
    event = await site.loop(COMES, GOES)
    site.record(a_minute(drive(WAY_IN)))
    if restart:
        with pytest.raises(asyncio.CancelledError):
            await site.work()
        site.restart()
    await site.work()
    rows = await site.rows()
    assert sorted((r.data["plate"], r.id == event) for r in rows) == [(A, True), (B, False)]
    assert (await site.state())["taken"][CAM] == sorted(str(r.id) for r in rows)


# --- the edge's side: rows wait for the recording, but not for good ----------------------------


@pytest.mark.parametrize(("rec", "note"), [
    ({"dir": "x", "mode": "terus"}, "WAITING"),
    ({"dir": None, "mode": "terus"}, None),
    ({"dir": "x", "mode": "gerakan"}, None),
])  # fmt: skip
async def test_a_passing_waits_only_where_all_is_recorded(
    db: Sessions, monkeypatch: pytest.MonkeyPatch, rec: dict[str, Any], note: str | None
) -> None:
    cfg = CFG.model_copy(update={"recording": RecordingConfig(**rec)})
    monkeypatch.setattr(test_events, "CFG", cfg)
    gate = Gate(db)
    await gate.switch(True)
    await gate.start()
    await gate.known()
    await gate.drive()
    await gate.wait(20)
    data = (await gate.one("PASSAGE")).data
    assert (data["photo_note"], data["process"]) == (note, "NO")
    assert data.get("checking") == (True if note else None)
    await gate.stop()


async def test_a_plate_or_a_pass_is_not_checked(
    db: Sessions, monkeypatch: pytest.MonkeyPatch
) -> None:
    cfg = CFG.model_copy(update={"recording": RecordingConfig(dir="x", mode="terus")})
    monkeypatch.setattr(test_events, "CFG", cfg)
    gate = Gate(db)
    await gate.switch(True)
    await gate.start()
    await gate.known()
    await gate.plate("D 8129 ZV")
    await gate.drive(15)
    await gate.wait(11)
    data = (await gate.one("PASSAGE")).data
    assert (data["process"], "checking" in data) == ("NO", False)
    await gate.stop()


@pytest.mark.parametrize("on", [True, False])
async def test_a_day_without_a_worker_closes_the_row(db: Sessions, on: bool) -> None:
    gate = Gate(db)
    old, new = _id_at(timedelta(days=2)), _id_at(timedelta(hours=2))
    async with db() as s, s.begin():
        for n, id_ in enumerate((old, new)):
            s.add(m.SiteEvent(id=id_, code="PASSAGE", at=T0, source_id=f"pass:{n}", sent_at=T0,
                              data={"photo_note": "WAITING", "plate": A}))  # fmt: skip
    await gate.switch(on)
    await gate.start()
    await gate.wait(15)
    await gate.stop()
    async with db() as s:
        rows = {r.id: r for r in await s.scalars(select(m.SiteEvent))}
    assert rows[old].data == {"photo_note": "NO_RECORDING", "plate": A}
    assert (rows[old].revision, rows[old].sent_at) == (2, None)
    assert (rows[new].data["photo_note"], rows[new].revision) == ("WAITING", 1)


# --- pictures ----------------------------------------------------------------------------------


async def at_once() -> None:
    """The gate is idle."""


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")
async def test_key_frames_alone_find_the_same_vehicle(site: Site) -> None:
    piece = site.write(0, a_minute(drive(WAY_IN)))
    cheap = await event_pictures._key_frames(piece, at_once)  # every 12th picture here: 2.4 s
    assert [round((b[0] - a[0]).total_seconds(), 1) for a, b in zip(cheap, cheap[1:], strict=False)]
    assert all(shot.shape == (180, 320) for _, shot in cheap)
    whole = list[Any]()
    list(event_pictures._every_second(piece, whole))
    nearest = [min(whole, key=lambda w: abs(w[0] - t)) for t, _ in cheap]
    off = [
        float(np.abs(a[1].astype(int) - b[1]).mean()) for a, b in zip(cheap, nearest, strict=True)
    ]
    assert np.median(off) < 6
    shots, every = await small_pictures(piece, at_once)
    assert every is None and len(shots) == 60  # too far apart: all of it was decoded
    assert VehicleFinder().box(shots[0][1]) is None


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")
async def test_ffmpeg_stands_still_while_a_pass_is_open(
    site: Site, monkeypatch: pytest.MonkeyPatch
) -> None:
    piece = site.write(0, a_minute(drive(WAY_IN)))
    cheap = await event_pictures._key_frames(piece, at_once)
    looked: list[int] = []
    started: list[asyncio.subprocess.Process] = []
    opened, ended, spawn = asyncio.Event(), asyncio.Event(), asyncio.create_subprocess_exec

    async def start(*args: Any, **more: Any) -> asyncio.subprocess.Process:
        slow = "sh", "-c", 'sleep 0.5; exec "$@"', "sh"  # not done before it is looked at
        started.append(await spawn(*slow, *args, **more))
        return started[0]

    async def idle() -> None:
        looked.append(1)
        if len(looked) == 2:  # the first look once it runs
            opened.set()
            await ended.wait()

    monkeypatch.setattr(asyncio, "create_subprocess_exec", start)
    task = asyncio.create_task(event_pictures._key_frames(piece, idle))
    await asyncio.wait_for(opened.wait(), 10)
    await asyncio.sleep(0.2)
    state = await asyncio.to_thread(
        subprocess.check_output, ["ps", "-o", "stat=", "-p", str(started[0].pid)], text=True
    )
    assert state.startswith("T") and not task.done()
    ended.set()
    again = await task
    assert [t for t, _ in again] == [t for t, _ in cheap] and len(again) > 10
    assert all(np.array_equal(a[1], b[1]) for a, b in zip(again, cheap, strict=True))


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")
@pytest.mark.parametrize("how", ["cancelled", "raises"])
async def test_an_ffmpeg_that_stands_still_is_gone_with_its_scan(
    site: Site, monkeypatch: pytest.MonkeyPatch, how: str
) -> None:
    """The worker stops, or the database goes away, while a pass is open."""
    piece = site.write(0, a_minute(drive(WAY_IN)))
    looked: list[int] = []
    started: list[asyncio.subprocess.Process] = []
    opened, ended, spawn = asyncio.Event(), asyncio.Event(), asyncio.create_subprocess_exec

    async def start(*args: Any, **more: Any) -> asyncio.subprocess.Process:
        slow = "sh", "-c", 'sleep 0.5; exec "$@"', "sh"
        started.append(await spawn(*slow, *args, **more))
        return started[0]

    async def idle() -> None:
        looked.append(1)
        if len(looked) == 2:
            opened.set()
            await ended.wait()
            raise ConnectionError

    async def state() -> str:
        ps = ["ps", "-o", "stat=", "-p", str(started[0].pid)]
        said = await asyncio.to_thread(subprocess.run, ps, text=True, capture_output=True)
        return str(said.stdout).strip()

    monkeypatch.setattr(asyncio, "create_subprocess_exec", start)
    task = asyncio.create_task(event_pictures._key_frames(piece, idle))
    await asyncio.wait_for(opened.wait(), 10)
    await asyncio.sleep(0.2)
    assert (await state()).startswith("T")
    if how == "cancelled":
        task.cancel()
    else:
        ended.set()
    with pytest.raises(asyncio.CancelledError if how == "cancelled" else ConnectionError):
        await asyncio.wait_for(task, 5)
    assert await state() == "" and started[0].returncode is not None  # no zombie either


@pytest.mark.parametrize("still", [False, True], ids=["runs", "stands still"])
@pytest.mark.parametrize("how", ["cancelled", "twice", "raises"])
async def test_a_scan_broken_off_in_a_burst_of_output_ends(
    site: Site, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, how: str, still: bool
) -> None:
    """wait() comes back only when the pipes are read to their end."""
    fake = tmp_path / "bin" / "ffmpeg"
    fake.parent.mkdir()
    fake.write_text(
        f"#!{sys.executable}\nimport os, time\nleft = 8_000_000\n"
        "while left:\n    left -= os.write(1, bytes(left))\ntime.sleep(60)\n"
    )
    fake.chmod(0o755)
    # ffmpeg runs on for a fifth of it before it is stopped
    monkeypatch.setattr(event_pictures, "SLICE_S", 10 if still else 100)
    monkeypatch.setenv("PATH", f"{fake.parent}:{os.environ['PATH']}")
    started: list[Any] = []
    looked, noise, spawn = [0], list[Any](), asyncio.create_subprocess_exec
    burst, open_ = asyncio.Event(), asyncio.Event()

    async def start(*args: Any, **more: Any) -> Any:
        started.append(await spawn(*args, **more, limit=1024))  # any burst is over it
        out = started[0].stdout
        feed = out.feed_data

        def fed(data: bytes) -> None:
            feed(data)
            if out._paused:
                burst.set()

        monkeypatch.setattr(out, "feed_data", fed)
        return started[0]

    async def idle() -> None:
        looked[0] += 1
        if looked[0] < 2:
            return
        await burst.wait()
        if still:
            await asyncio.sleep(3)  # ffmpeg is stopped after 2
        if how == "raises":
            raise ConnectionError
        open_.set()
        await asyncio.sleep(60)

    asyncio.get_running_loop().set_exception_handler(lambda _, told: noise.append(told))
    monkeypatch.setattr(asyncio, "create_subprocess_exec", start)
    task = asyncio.create_task(event_pictures._key_frames(tmp_path / "20261228T050000Z.mp4", idle))
    if how != "raises":
        await asyncio.wait_for(open_.wait(), 10)
        task.cancel()
    if how == "twice":
        await asyncio.sleep(0)
        await asyncio.sleep(0)
        task.cancel()
    done, _ = await asyncio.wait({task}, timeout=5)
    assert done, "the scan never ends"
    assert task.cancelled() if how != "raises" else type(task.exception()) is ConnectionError
    await asyncio.wait_for(started[0].wait(), 5)  # after a second cancel nobody waited for it
    with pytest.raises(ProcessLookupError):
        os.kill(started[0].pid, 0)
    del task, done
    gc.collect()
    await asyncio.sleep(0)
    assert not noise


async def test_without_ffmpeg_every_picture_is_decoded(
    site: Site, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def missing(*_: object, **__: object) -> None:
        raise FileNotFoundError("ffmpeg")

    monkeypatch.setattr(asyncio, "create_subprocess_exec", missing)
    shots, every = await small_pictures(site.write(0, road(10)), at_once)
    assert every is None and len(shots) == 10


async def test_a_scan_that_is_cancelled_leaves_no_ffmpeg(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    class Hanging:
        returncode: int | None = None
        killed = asyncio.Event()

        async def communicate(self) -> None:
            await self.killed.wait()

        def kill(self) -> None:
            self.killed.set()

    proc = Hanging()

    async def spawn(*_: object, **__: object) -> Hanging:
        return proc

    monkeypatch.setattr(asyncio, "create_subprocess_exec", spawn)
    task = asyncio.create_task(small_pictures(tmp_path / "20261228T050000Z.mp4", at_once))
    await asyncio.sleep(0.01)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert proc.killed.is_set()


PERSON: Box = (200, 60, 236, 130)  # walks on the road just before the truck is there


@pytest.mark.parametrize("missing", [False, True])
async def test_the_photo_is_of_the_vehicle_not_of_who_walked_there_before(
    site: Site, monkeypatch: pytest.MonkeyPatch, missing: bool
) -> None:
    """No way (the recording ends while it stands) and no plate."""
    site.eyes.plates = {}
    walks = [picture(PERSON, truck=paint(GREEN))] * 3
    site.record(
        a_minute(drive(WAY_IN, RED)) + a_minute(walks, [picture(STAND, truck=paint(BLUE))] * 37)
    )
    site.clock = site.worker.clock = FakeClock(at(3800))  # no recording after it
    await site.alive(3790)
    windows: list[tuple[datetime, datetime]] = []

    async def shots(pieces: Any, window: tuple[datetime, datetime], *more: Any) -> list[Image]:
        windows.append(window)
        if missing and window[1] > at(84):
            return []
        return await best_shots(pieces, window, *more)

    monkeypatch.setattr(event_evidence, "best_shots", shots)
    await site.work()
    row = (await site.rows())[1]
    assert (row.data["direction"], row.data["photo_note"]) == (None, "NO_PLATE")
    assert any(a < at(82) for a, _ in windows)  # the person was looked at
    photos = [p for p in await site.photos() if p.event_id == row.id]
    if missing:
        assert photos == []
        return
    [photo] = photos
    kept = cv2.imread(photo.path)
    assert kept is not None and int(np.argmax(kept.reshape(-1, 3).mean(axis=0))) == BLUE


@pytest.mark.parametrize("cut", [False, True])
async def test_a_window_is_read_without_the_seconds_around_it(site: Site, cut: bool) -> None:
    shots = [np.full((180, 320, 3), i * 4, np.uint8) for i in range(60)]
    piece = site.write(0, shots)
    if cut:
        data = piece.read_bytes()
        piece.write_bytes(data[: len(data) * 3 // 4])
    whole = (0.0, 0.0, 1.0, 1.0)
    got = await best_shots([piece], (at(20), at(23)), lambda _: whole, 12, at_once)
    levels = sorted({round(float(img[:, :, 1].mean()) / 4) for img in got})
    assert len(got) == 10 and levels == [20, 21, 22, 23]
    assert await best_shots([piece], (at(20), at(23)), lambda _: None, 12, at_once) == []


async def test_a_photo_fits_the_clouds_limits() -> None:
    noise = np.random.default_rng(1).integers(0, 256, (1440, 2560, 3), np.uint8)
    done: list[bytes] = []
    looks: list[int] = []

    async def idle() -> None:
        looks.append(len(done))

    await in_slices(webp(noise, done), idle)
    [data] = done
    assert len(looks) > 3  # the gate is looked at between two tries
    small = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    assert small is not None
    assert len(data) <= 200_000 and max(small.shape) <= 1920


async def test_no_plate_reaches_the_log(site: Site, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG, "spbe_edge")
    site.record(a_minute(drive(WAY_IN)))
    await site.work()
    assert (await site.one()).data["plate"] == A
    assert A not in caplog.text and str(site.tmp) not in caplog.text


# --- what a weak read may change ---------------------------------------------------------------

NEAR_B, CUT_B = "D 8223 AC", "D 8222 A"  # one digit wrong; cut short


@pytest.mark.parametrize("read", [NEAR_B, CUT_B])
@pytest.mark.parametrize("mark", ["plate", "tag_plate", "pass"])
async def test_a_weak_read_of_its_own_plate_keeps_the_verdict(
    site: Site, mark: str, read: str
) -> None:
    visit = await site.raised(22, B)
    marks: dict[str, Any] = {} if mark == "pass" else {mark: B}
    event = await site.loop(
        COMES + 2, GOES - 1, process="YES", opened_by="PASS", visit_id=visit, **marks
    )
    site.eyes.plates = {BLUE: read}
    assert await judged(site) == ("YES", "PASS", None, marks.get("plate"))
    row = await site.one()
    assert (row.id, row.visit_id, row.data["photo_note"]) == (event, visit, "OK")


@pytest.mark.parametrize("mark", ["plate", "tag_plate", "pass"])
async def test_another_plate_read_once_is_no_proof(site: Site, mark: str) -> None:
    visit = await site.raised(22, B)
    marks: dict[str, Any] = {} if mark == "pass" else {mark: B}
    await site.loop(COMES + 2, GOES, process="YES", opened_by="PASS", visit_id=visit, **marks)

    def on_look() -> None:
        if site.eyes.looked == 2:
            site.eyes.plates = {}

    site.eyes.on_look = on_look
    assert await judged(site) == ("YES", "PASS", None, marks.get("plate"))
    assert (await site.one()).visit_id == visit


@pytest.mark.parametrize(
    ("says", "want"),
    [
        (C, ("UNKNOWN", "PASS", "PLATE_DIFFERS", A)),
        (B, ("YES", "PASS", None, B)),
        (NEAR_B, ("YES", "PASS", None, None)),
    ],
)
async def test_claude_overrules_a_sure_read_only_for_the_tag(
    site: Site, says: str, want: tuple[Any, ...]
) -> None:
    """A truck with another truck's tag, read twice: a third plate from Claude excuses nobody."""
    site.claude = Claude(says)
    site.restart()
    visit = await site.raised(COMES, B)
    marks: dict[str, Any] = {"tag_plate": B, "seen_by": ["loop", "tag"]}
    await site.loop(COMES + 2, GOES, process="YES", opened_by="PASS", visit_id=visit, **marks)
    assert await judged(site) == want
    assert site.claude.asked == 1


@pytest.mark.parametrize(
    ("read", "first"), [(NEAR_B, ("YES", None)), (A, ("UNKNOWN", "PLATE_DIFFERS"))]
)
async def test_a_misread_truck_keeps_its_pass_from_the_next(
    site: Site, read: str, first: tuple[str, str | None]
) -> None:
    visit = await site.raised(10, B)
    await site.loop(12, 18, process="YES", opened_by="PASS", visit_id=visit)
    hand: dict[str, Any] = {
        "action": "open",
        "which": "left",
        "why": "HAND",
        "result": "ok",
        "refusal": None,
    }
    await site.put("BARRIER", 28, lane="IN-1", **hand)
    await site.loop(32, 38, opened_by="HAND")
    site.eyes.plates = {BLUE: read}
    site.record(a_minute(drive(WAY_IN, stand=2), road(9), drive(WAY_IN, GREEN, stand=2), lead=10))
    await site.work()
    one, two = await site.rows()
    assert ((one.data["process"], one.data["reason"]), one.visit_id) == (first, visit)
    assert (two.data["process"], two.visit_id) == ("NO", None)


async def test_the_camera_never_turns_no_into_yes(site: Site) -> None:
    await site.raised(COMES, A)
    await site.loop(COMES + 2, GOES)
    assert await judged(site) == ("UNKNOWN", "NOT_APP", "EDGE_GAP", A)
    assert (await site.one()).visit_id is None


async def test_the_recorder_leaves_a_differing_trucks_pass_with_it() -> None:
    visit = uuid.uuid4()
    raised = m.SiteEvent(
        id=uuid7(), code="BARRIER", at=at(10), lane="IN-1", visit_id=visit,
        data={"action": "open", "why": "PASS", "result": "ok"},
    )  # fmt: skip
    first = passage(12, 18, process="UNKNOWN", reason="PLATE_DIFFERS", plate=A, seen_by=["loop"])
    first.source_id, first.visit_id = "pass:loop:x", visit
    second = Vehicle(at(32), at(38), frozenset({"loop"}))
    assert around([raised, first], second).raises == ()
    first.visit_id = None  # the gate read another plate: whose pass it was is not known
    assert len(around([raised, first], second).raises) == 1


async def test_a_pass_of_the_way_in_is_kept_after_the_truck_left(site: Site) -> None:
    visit = await site.raised(22, A)
    await site.loop(400, 405, process="YES", opened_by="PASS", visit_id=visit, direction="OUT")
    site.record(a_minute(drive(WAY_IN)))
    await site.work()
    row = (await site.rows())[0]
    assert (row.data["process"], row.visit_id) == ("YES", visit)


async def test_a_plate_the_gate_read_is_a_plate(site: Site) -> None:
    await site.loop(COMES, GOES, plate=A, plate_by="camera")
    await site.loop(100, 105, plate=B, plate_by="camera")
    site.eyes.plates = {}
    site.record(a_minute(drive(WAY_IN)) + road(120))
    await site.work()
    assert [r.data["photo_note"] for r in await site.rows()] == ["OK", None]


async def test_a_loop_that_was_unsure_gets_the_cameras_times(site: Site) -> None:
    source = f"loop:{CFG.lanes[0].io.module}/{CFG.lanes[0].io.loop_input}:{at(5).isoformat()}"
    await site.put("LOOP", 5, 300, source=source, lanes=["IN-1", "OUT-1"], unsure=True)
    await site.loop(5, 300, process="UNKNOWN", opened_by="UNKNOWN", reason="EDGE_GAP")
    site.record(a_minute(drive(WAY_IN)))
    await site.work()
    row = await site.one()
    assert at(18) <= row.at <= at(COMES + 2) and row.until is not None
    assert at(GOES - 4) <= row.until <= at(GOES + 2)
    assert (row.data["process"], row.data["reason"]) == ("UNKNOWN", "EDGE_GAP")


# --- a file that raises ------------------------------------------------------------------------


@pytest.mark.parametrize("where", ["best_shots", "webp", "finder", "write"])
async def test_a_file_that_raises_is_given_up_after_two_tries(
    site: Site, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture, where: str
) -> None:
    first = site.write(0, a_minute(drive(WAY_IN)))
    site.write(60, a_minute(drive(WAY_IN, GREEN)))
    tries: list[int] = []

    def bad() -> None:
        tries.append(1)
        raise ValueError(f"about {A}")

    if where == "best_shots":

        async def shots(near: Any, *args: Any) -> Any:
            return bad() if first in near else await best_shots(near, *args)

        monkeypatch.setattr(event_evidence, "best_shots", shots)
    elif where == "webp":

        def encode(img: Image, done: list[bytes]) -> Any:
            blue = int(np.argmax(img.reshape(-1, 3).mean(axis=0))) == BLUE
            return bad() if blue else webp(img, done)

        monkeypatch.setattr(event_evidence, "webp", encode)
    elif where == "finder":
        feed = VehicleFinder.feed

        def fed(self: VehicleFinder, t: datetime, small: Any) -> Any:
            return bad() if t < at(60) else feed(self, t, small)

        monkeypatch.setattr(VehicleFinder, "feed", fed)
    else:
        write = EvidenceWorker._write

        async def written(
            self: Any, db: Any, event: Any, new: Any, s: Any, car: Any, *a: Any
        ) -> Any:
            return bad() if car.plate == A else await write(self, db, event, new, s, car, *a)

        monkeypatch.setattr(EvidenceWorker, "_write", written)

    assert await site.worker.step()
    site.restart()
    await site.work()
    assert len(tries) == 2
    assert (await site.state())["failed"] == {f"{CAM}/{first.name}": 2}
    if where != "finder":  # without its first minute that finder knows no road yet
        assert (await site.one()).data["plate"] == B
    assert f"{first.name}: ValueError" in caplog.text and A not in caplog.text
    site.restart()
    assert await site.work() == 0 and len(tries) == 2


async def test_a_database_that_is_away_costs_no_try(
    site: Site, monkeypatch: pytest.MonkeyPatch
) -> None:
    site.record(a_minute(drive(WAY_IN)))
    write, tries = EvidenceWorker._write, list[int]()

    async def away(self: Any, *args: Any) -> None:
        tries.append(1)
        if len(tries) < 4:
            raise InterfaceError("", None, ConnectionError())
        await write(self, *args)

    monkeypatch.setattr(EvidenceWorker, "_write", away)
    for _ in range(3):
        with pytest.raises(InterfaceError):
            await site.work()
        site.restart()
    await site.work()
    assert (await site.one()).data["plate"] == A
    assert "failed" not in await site.state()


async def test_a_truck_at_the_end_that_raises_does_not_block(
    site: Site, monkeypatch: pytest.MonkeyPatch
) -> None:
    site.record(LEAD + road(20) + drive(WAY_IN, GREEN, stand=30)[:20])
    await site.work()
    tries: list[int] = []

    async def shots(*_: Any) -> Any:
        tries.append(1)
        raise ValueError

    monkeypatch.setattr(event_evidence, "best_shots", shots)
    site.clock = site.worker.clock = FakeClock(at(3800))
    await site.alive(3790)
    for _ in range(4):
        await site.work()
        site.restart()
    assert len(tries) == 2 and len(await site.rows()) == 1


# --- a truck still on the loop -----------------------------------------------------------------

DAY = int((START - T0).total_seconds())  # the recorder's harness starts then


class Both:
    """The real recorder and the worker, on one clock."""

    def __init__(self, gate: Gate, site: Site) -> None:
        self.gate, self.site = gate, site

    async def wait(self, seconds: int) -> None:
        """The worker looks every half minute."""
        for _ in range(seconds // 30):
            await self.gate.wait(30)
            await self.work()

    async def work(self) -> None:
        self.site.clock = self.site.worker.clock = FakeClock(self.gate.clock.now())
        await self.site.work()


@pytest.fixture
async def both(site: Site, monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[Both]:
    cfg = CFG.model_copy(update={"recording": site.cfg.recording})
    monkeypatch.setattr(test_events, "CFG", cfg)
    async with site.db() as s, s.begin():  # the recorder starts for the first time
        await s.execute(delete(m.SyncState))
    gate = Gate(site.db)
    await gate.start()
    await gate.known()
    yield Both(gate, site)
    await gate.stop()


@pytest.mark.parametrize("stands", [240, 1200])
@pytest.mark.parametrize("mark", ["tag", "plate", None])
async def test_a_truck_still_on_the_loop_is_one_and_never_no(
    both: Both, stands: int, mark: str | None
) -> None:
    """Its tag is not registered, or the gate misread its plate, or neither; the camera lost it."""
    gate, site = both.gate, both.site
    site.write(DAY, a_minute(drive(WAY_IN)))
    site.write(DAY + 60, road(60))
    await gate.wait(20)
    visit = await gate_pass(site, DAY + 20, A)
    await gate.wait(5)
    if mark == "tag":
        await gate.tag(UNKNOWN_EPC)
    elif mark == "plate":
        await gate.plate("D 8117 AB")
    await gate.loop("occupied")
    await gate.wait(125)
    await both.wait(stands)
    early = [r.source_id[:9] for r in await site.rows()]
    assert early == ([] if stands < 600 else ["pass:cam:"])
    await gate.loop("clear")
    await both.wait(180)
    rows = await site.rows()
    assert len(rows) == (1 if stands < 600 else 2)
    assert "NO" not in [r.data["process"] for r in rows]
    loop = next(r for r in rows if r.source_id.startswith("pass:loop:"))
    if mark != "plate":
        assert (loop.data["process"], loop.visit_id) == ("YES", visit)
    if stands < 600:
        assert "camera" in loop.data["seen_by"] and loop.data["photo_note"] == "OK"


async def gate_pass(site: Site, second: float, plate: str | None) -> uuid.UUID:
    visit = await site.raised(second, plate)
    async with site.db() as s, s.begin():
        await s.execute(
            update(m.SiteEvent).where(m.SiteEvent.visit_id == visit)
            .values(at=T0 + timedelta(seconds=second))
        )  # fmt: skip
    return visit


@pytest.mark.parametrize(
    ("read", "owner"), [(None, B), (B, B), (NEAR_B, B), (A, None)], ids=lambda p: p or "none"
)
async def test_only_a_plate_gives_a_camera_passing_the_pass(
    both: Both, read: str | None, owner: str | None
) -> None:
    """A pass for B or for an unknown truck, a vehicle the loop missed, then one on the loop within
    10 minutes."""
    gate, site = both.gate, both.site
    site.eyes.plates = {BLUE: read} if read else {}
    site.write(DAY, a_minute(drive(WAY_IN)))
    site.write(DAY + 60, road(60))
    await gate.wait(20)
    visit = await gate_pass(site, DAY + 20, owner)
    await both.wait(180)
    camera = await site.one()
    await gate.drive(8)
    await both.wait(30)
    loop = (await site.rows())[1]
    assert loop.source_id.startswith("pass:loop:")
    named = read is not None and owner is not None
    want = ("NO", None) if named else ("YES", visit)
    assert (loop.data["process"], loop.visit_id) == want
    told = (camera.data["process"], camera.data["reason"], camera.visit_id)
    assert told == (("YES", None, visit) if named else ("UNKNOWN", "CAMERA_ONLY", None))
    assert camera.data["allowed"] is False


async def second_pass(site: Site, second: float, plate: str) -> uuid.UUID:
    """A pass for another truck than gate_pass's."""
    visit = await gate_pass(site, second, None)
    async with site.db() as s, s.begin():
        truck = list(await s.scalars(select(m.Vehicle).order_by(m.Vehicle.id)))[1]
        truck.plate_display, truck.plate_key = plate, plate.replace(" ", "")
        ours = select(m.SiteEvent.attempt_id).where(m.SiteEvent.visit_id == visit)
        await s.execute(
            update(m.Attempt).where(m.Attempt.id == ours.scalar_subquery())
            .values(vehicle_id=truck.id)
        )  # fmt: skip
    return visit


@pytest.mark.parametrize("read", [B, NEAR_B])
@pytest.mark.parametrize("other", [C, None], ids=lambda p: p or "none")
async def test_two_passes_never_give_three_yes(both: Both, read: str, other: str | None) -> None:
    """Free passes for C or an unknown truck and for B; the loop misses B and the camera reads it,
    then two vehicles come over the loop."""
    gate, site = both.gate, both.site
    site.eyes.plates = {BLUE: read}
    site.write(DAY, a_minute(drive(WAY_IN)))
    site.write(DAY + 60, road(60))
    await gate.wait(20)
    first = await gate_pass(site, DAY + 12, other)
    second = await second_pass(site, DAY + 20, B)
    await both.wait(180)
    camera = await site.one()
    assert (camera.data["process"], camera.visit_id) == ("YES", second)
    assert camera.data["plate"] == (B if read == B else None)
    for _ in range(2):
        await gate.drive(8)
        await both.wait(30)
    told = [(r.data["process"], r.visit_id) for r in await site.rows()]
    assert told == [("YES", second), ("YES", first), ("NO", None)]


@pytest.mark.parametrize("read", [B, NEAR_B])
@pytest.mark.parametrize("other", [C, None], ids=lambda p: p or "none")
@pytest.mark.parametrize("b_first", [False, True])
@pytest.mark.parametrize("late", [False, True])
async def test_never_more_yes_than_passes(
    both: Both, read: str, other: str | None, b_first: bool, late: bool
) -> None:
    """late: three vehicles are judged from the loop before the worker gets to the camera's."""
    gate, site = both.gate, both.site
    site.eyes.plates = {BLUE: read}
    site.write(DAY, a_minute(drive(WAY_IN)))
    site.write(DAY + 60, road(60))
    await gate.wait(20)
    await gate_pass(site, DAY + (18 if b_first else 12), other)
    await second_pass(site, DAY + (12 if b_first else 18), B)
    if late:
        await gate.wait(60)
    else:
        await both.wait(180)
    for _ in range(3):
        await gate.drive(8)
        await gate.wait(30)
        if not late:
            await both.work()
    if late:
        await both.wait(180)
    rows = await site.rows()
    said = [r.data["process"] for r in rows]
    assert len(rows) == 4 and said.count("YES") <= 2, said
    visits = [r.visit_id for r in rows if r.visit_id]
    assert len(visits) == len(set(visits))


async def test_a_plate_that_contradicts_the_row_names_no_pass(site: Site) -> None:
    """The first camera read A twice, the second read B once; the pass is B's."""
    await site.raised(COMES + 2, B)
    await second_camera(site)
    site.record(a_minute(drive(WAY_IN)))
    await site.work()
    first = await site.one()
    assert (first.data["process"], first.data["plate"]) == ("UNKNOWN", A)
    looks: list[int] = []

    def read(crop: Image) -> tuple[str, float]:
        looks.append(1)
        return (B if len(looks) == 1 else ""), 0.9

    site.eyes.read = read  # type: ignore[method-assign]
    site.write(0, a_minute(drive(WAY_IN)), cam="ANPR-002")
    await site.work()
    assert looks
    rows = await site.rows()
    assert "YES" not in [r.data["process"] for r in rows]
    assert [r.data["plate"] for r in rows if r.id == first.id] == [A]


async def test_a_plate_near_two_passes_names_neither(both: Both) -> None:
    gate, site = both.gate, both.site
    site.eyes.plates = {BLUE: "D 8223 AC"}
    site.write(DAY, a_minute(drive(WAY_IN)))
    site.write(DAY + 60, road(60))
    await gate.wait(20)
    await gate_pass(site, DAY + 12, "D 8224 AC")
    await second_pass(site, DAY + 20, B)
    await both.wait(180)
    camera = await site.one()
    told = (camera.data["process"], camera.data["reason"], camera.visit_id)
    assert told == ("UNKNOWN", "CAMERA_ONLY", None)


async def test_a_pass_without_a_visit_is_no_yes_for_the_camera(site: Site) -> None:
    visit = await site.raised(COMES + 2, A)
    async with site.db() as s, s.begin():
        ours = m.SiteEvent.visit_id == visit
        await s.execute(update(m.SiteEvent).where(ours).values(visit_id=None))
    site.record(a_minute(drive(WAY_IN)))
    await site.work()
    row = await site.one()
    told = (row.data["process"], row.data["reason"], row.visit_id)
    assert told == ("UNKNOWN", "CAMERA_ONLY", None)


@pytest.mark.parametrize("owner", [A, None], ids=lambda p: p or "none")
async def test_the_other_cameras_plate_may_name_the_pass_later(
    site: Site, owner: str | None
) -> None:
    visit = await site.raised(COMES + 2, owner)
    await second_camera(site)
    site.eyes.plates = {}
    site.record(a_minute(drive(WAY_IN)))
    await site.work()
    first = await site.one()
    assert (first.data["process"], first.visit_id) == ("UNKNOWN", None)
    site.eyes.plates = {BLUE: A}
    site.write(0, a_minute(drive(WAY_IN)), cam="ANPR-002")
    await site.work()
    row = await site.one()
    want = ("YES", None, visit) if owner else ("UNKNOWN", "CAMERA_ONLY", None)
    assert (row.data["process"], row.data["reason"], row.visit_id) == want
    assert row.data["plate"] == A


async def test_the_recorder_says_who_is_still_there(both: Both) -> None:
    gate, site = both.gate, both.site
    await gate.loop("occupied")
    since = gate.clock.now()
    await gate.wait(70)
    io = CFG.lanes[0].io
    assert await site.state("events_open") == {
        f"loop:{io.module}/{io.loop_input}:": since.isoformat()
    }
    await gate.loop("clear")
    await gate.wait(5)
    assert await site.state("events_open") is not None  # gone, not yet judged
    await gate.wait(10)
    assert await site.state("events_open") is None
    await gate.loop("occupied")
    await gate.wait(70)
    await gate.stop()  # the edge dies with a truck there: the next run knows nothing of it
    await gate.start()
    assert await site.state("events_open") is None


async def test_an_older_recorder_says_nothing_and_the_worker_goes_on(site: Site) -> None:
    site.record(a_minute(drive(WAY_IN)))
    async with site.db() as s:
        assert await s.get(m.SyncState, "events_open") is None
    await site.work()
    await site.one()


# --- small bounds ------------------------------------------------------------------------------


async def test_a_file_from_the_future_makes_no_holes(site: Site) -> None:
    site.write(60 * 60 * 24 * 300, road(60))  # written while the PC's clock was wrong
    for i in range(3):
        site.write(60 * i, road(60))
        await site.work()
    assert await site.rows("SYSTEM") == []


async def test_a_pass_left_open_days_ago_holds_nothing_up(site: Site) -> None:
    async with site.db() as s, s.begin():
        lane = await s.scalar(select(m.Lane.id).where(m.Lane.code == "IN-1"))
        s.add(m.Attempt(id=_id_at(timedelta(days=2)), lane_id=lane, started_at=T0))
    site.record(a_minute(drive(WAY_IN)))
    await asyncio.wait_for(site.work(), 60)
    await site.one()


async def test_no_picture_is_decoded_while_a_pass_is_open(
    site: Site, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A pass that opens in the middle of it stops the decoding within a slice."""
    monkeypatch.setattr(event_pictures, "SLICE_S", 0.0)
    piece = site.write(0, a_minute(drive(WAY_IN)))
    looked: list[int] = []
    opened, ended = asyncio.Event(), asyncio.Event()

    def box(_: Any) -> tuple[float, float, float, float]:
        looked.append(1)
        return 0.0, 0.0, 1.0, 1.0

    async def idle() -> None:
        if len(looked) == 3 and not ended.is_set():
            opened.set()
            await ended.wait()

    task = asyncio.create_task(best_shots([piece], (at(20), at(26)), box, 12, idle))
    await asyncio.wait_for(opened.wait(), 10)
    await asyncio.sleep(0.2)
    assert len(looked) == 3
    ended.set()
    assert len(await task) == 12 and len(looked) > 20


# --- the plate on the vehicle's picture ---------------------------------------------------------


class Painted:
    """The text models on a drawn truck: each line a rectangle of its own grey. As PP-OCR, the
    detector sees a picture shrunk to 736 px, and no line lower than 8 px in it."""

    def __init__(self, *lines: tuple[str, tuple[int, int, int, int]], width: int = 1320) -> None:
        self.texts = [text for text, _ in lines]
        self.img = np.zeros((1000, width, 3), np.uint8)
        for n, (_, (x, y, w, h)) in enumerate(lines, 1):
            self.img[y : y + h, x : x + w] = n * 10

    def detect(self, img: Image) -> list[PlateBox]:
        shrunk = min(1.0, 736 / max(img.shape[:2]))
        found = [cv2.boundingRect((img[:, :, 0] == n * 10).astype(np.uint8))
                 for n in range(1, len(self.texts) + 1)]  # fmt: skip
        return [PlateBox((x, y, w, h), 0.9) for x, y, w, h in found if h * shrunk >= 8]

    def read(self, crop: Image) -> tuple[str, float]:
        text = self.texts[int(crop.max()) // 10 - 1]
        return text, 0.9

    async def plate(self, site: Site) -> FrameReading | None:
        site.worker.detector = site.worker.ocr = self
        return await site.worker._read_picture(self.img)


SIGNS = [(text, (100, 400 + 70 * n, 500, 60 - n)) for n, text in enumerate(
    ["ELPIJI", "PT CONTOH", "AGEN RESMI", "HATI HATI", "JAGA JARAK"]
)]  # fmt: skip


async def test_a_plate_lower_than_five_signs_is_read(site: Site) -> None:
    read = await Painted(*SIGNS, (A, (700, 800, 150, 36))).plate(site)
    assert read is not None and read.plate.display == A
    assert read.box.bbox == (700, 800, 150, 36)  # in the whole picture, for Claude's close-up


@pytest.mark.parametrize("x", [0, 380, 560, 730, 1170])  # the edges of the squares among them
async def test_a_plate_too_small_once_shrunk_is_read_whole(site: Site, x: int) -> None:
    read = await Painted((A, (x, 700, 150, 13))).plate(site)
    assert read is not None and read.box.bbox == (x, 700, 150, 13)


@pytest.mark.parametrize("text", ["D 12 AB", "B 1234", "JL RAYA 45", "KM 7", "D 45"])
async def test_an_address_is_no_plate(site: Site, text: str) -> None:
    assert await Painted((text, (300, 700, 300, 50))).plate(site) is None


async def test_text_high_on_the_truck_is_not_looked_at(site: Site) -> None:
    assert await Painted((B, (300, 200, 300, 50))).plate(site) is None


# --- hours later, and another clock -------------------------------------------------------------


@pytest.fixture
def empty_files(monkeypatch: pytest.MonkeyPatch) -> None:
    """A file without a byte is ten minutes of the empty road."""
    gray = np.asarray(small_gray(EMPTY), np.uint8)

    async def pictures(piece: Path, idle: Any) -> Any:
        if await asyncio.to_thread(piece.read_bytes):
            return await small_pictures(piece, idle)
        start = datetime.strptime(piece.stem, "%Y%m%dT%H%M%SZ").replace(tzinfo=UTC)
        return [(start + timedelta(seconds=n), gray) for n in range(600)], 1.0

    monkeypatch.setattr(event_evidence, "small_pictures", pictures)


def ten_minutes(site: Site, second: int) -> None:
    piece = site.dir / CAM / f"{at(second):%Y%m%dT%H%M%SZ}.mp4"
    piece.touch()
    site.written(piece, second + 600)


async def quiet(site: Site, since: int, hours: float) -> None:
    """Footage of the empty road, read as it comes."""
    for second in range(since, since + int(hours * 3600), 600):
        ten_minutes(site, second)
        site.clock = site.worker.clock = FakeClock(at(second + 690))
        await site.alive(second + 680)
        await site.work()


@pytest.mark.parametrize("who", ["seen", "unclear", "nobody"])
async def test_a_verdict_stands_hours_later(site: Site, empty_files: None, who: str) -> None:
    """What the worker forgets after two hours is not "nobody came"."""
    event = await site.loop(60 + COMES + 2, 60 + GOES - 1, checking=True)
    person = [*road(3), *([picture((0, 20, 110, 180))] * 8)]  # near the post in the loop's time
    then = {"seen": drive(WAY_IN), "unclear": person, "nobody": []}[who]
    site.record(a_minute(drive(WAY_IN, GREEN), lead=5) + a_minute(then) + road(60))
    await site.work()
    [row, *_] = [r for r in await site.rows() if r.id == event]
    want = {"seen": ("NO", None), "unclear": ("UNKNOWN", "NOT_SEEN")}.get(
        who, ("UNKNOWN", "NO_VEHICLE")
    )
    said = row.data["process"], row.data["reason"], row.revision
    assert said[:2] == want and ("camera" in row.data["seen_by"]) == (who == "seen")
    await quiet(site, 180, 2.5)
    [row, *_] = [r for r in await site.rows() if r.id == event]
    assert (row.data["process"], row.data["reason"], row.revision) == said


async def test_nobody_came_is_told_in_a_backlog_of_hours_too(site: Site, empty_files: None) -> None:
    hours = (0, 3600, 10800)  # one in each block of two hours, after a truck that shows the road
    for start in hours:
        site.write(start, a_minute(drive(WAY_IN)))
        for second in range(start + 60, start + 3600, 600):
            ten_minutes(site, second)
    events = [await site.loop(t + 300, t + 308) for t in hours]
    site.clock = site.worker.clock = FakeClock(at(5 * 3600))
    await site.alive(5 * 3600 - 10)
    await site.work(80)
    rows = {r.id: r.data["reason"] for r in await site.rows()}
    assert [rows[e] for e in events] == ["NO_VEHICLE"] * 3


async def test_a_row_the_camera_saw_is_never_nobodys(site: Site) -> None:
    event = await site.loop(COMES + 2, GOES - 1, seen_by=["loop", "camera"])
    await site.worker._close_one(event, None, "NO_VEHICLE")
    assert (await site.one()).data["process"] == "NO"


async def test_a_loop_passing_before_the_first_picture_is_not_judged(site: Site) -> None:
    """Its vehicle may have gone just before."""
    event = await site.loop(5, 8)
    site.record(a_minute(drive(WAY_IN)))
    site.record(road(120), start=60)
    await site.work()
    [row] = [r for r in await site.rows() if r.id == event]
    assert row.data["process"] == "NO"


@pytest.mark.parametrize("restart", [False, True])
async def test_a_clock_set_back_hides_no_vehicle_and_doubles_no_row(
    site: Site, restart: bool, caplog: pytest.LogCaptureFixture
) -> None:
    site.record(a_minute(drive(WAY_IN)))
    site.record(road(540), start=60)
    site.record(a_minute(drive(WAY_IN, GREEN)), start=600)
    site.record(road(540), start=660)
    site.clock = site.worker.clock = FakeClock(at(1300))
    await site.alive(1290)
    await site.work()
    before = {r.id: r.revision for r in await site.rows()}
    assert len(before) == 2
    # ten minutes back: the recorder begins new files under the new time
    site.clock = site.worker.clock = FakeClock(at(700))
    if restart:
        site.restart()
    await site.alive(690)
    await site.work()
    assert caplog.text.count("clock was set back") == 1
    kept = await site.state()
    assert all(b <= at(700).isoformat() for _, b in kept["done"][CAM])
    site.write(705, a_minute(drive(WAY_IN, RED)))
    site.write(765, road(60))
    site.write(825, road(60))
    event = await site.loop(705 + COMES + 2, 705 + GOES - 1)
    site.clock = site.worker.clock = FakeClock(at(1000))
    if restart:
        site.restart()
    await site.alive(990)
    await site.work()
    [row] = [r for r in await site.rows() if r.id == event]
    assert (row.data["plate"], row.data["seen_by"]) == (C, ["loop", "camera"])
    # and once the old files' hours have come again
    site.clock = site.worker.clock = FakeClock(at(1400))
    await site.alive(1390)
    await site.work()
    assert {r.id: r.revision for r in await site.rows()} == before | {event: 2}
    assert caplog.text.count("clock was set back") == 1


async def test_a_small_step_of_the_clock_reads_nothing_again(site: Site) -> None:
    site.record(a_minute(drive(WAY_IN)))
    site.record(road(480), start=60)
    await site.work()
    kept, looked, read = await site.state(), site.eyes.looked, set(site.worker._read)
    site.clock = site.worker.clock = FakeClock(at(597))
    await site.work()
    assert (await site.state(), site.eyes.looked, site.worker._read) == (kept, looked, read)


async def test_a_wrong_first_day_ahead_does_not_hide_the_days_until_then(site: Site) -> None:
    site.clock = site.worker.clock = FakeClock(at(86400))
    async with site.db() as s, s.begin():
        await s.execute(delete(m.SiteEvent))
    await site.alive(590)
    await site.work()  # it begins "today", a day ahead
    site.clock = site.worker.clock = FakeClock(at(10))
    await site.work()
    site.record(a_minute(drive(WAY_IN)))
    site.clock = site.worker.clock = FakeClock(at(600))
    await site.work()
    await site.one()


async def test_a_row_the_camera_had_before_a_restart_takes_no_second_vehicle(site: Site) -> None:
    """Two trucks close together, one on the loop: the second is a row of its own."""
    event = await site.loop(COMES, GOES)
    site.eyes.plates = {}
    site.write(0, a_minute(drive(WAY_IN)))
    site.write(60, a_minute(road(1), lead=0))
    await site.work()
    assert (await site.one()).data["seen_by"] == ["loop", "camera"]
    site.restart()
    await site.work()  # its first step loads what was kept
    s = Sighting(at(GOES + 9), at(GOES + 20), "IN", at(GOES + 4), at(GOES + 9), False)
    portal = site.worker._portal("IN-1")
    assert await site.worker._passings(CAM, {CAM: "IN-1"}, portal, s) == []
    two = {CAM: "IN-1", "ANPR-002": "OUT-1"}  # the other camera may have seen this same truck
    assert await site.worker._passings(CAM, two, portal, s) == []
    [row] = await site.worker._passings("ANPR-002", two, portal, s)
    assert row.id == event


@pytest.mark.parametrize("note", ["WAITING", "OK"])
@pytest.mark.parametrize("process", ["YES", "NO"])
async def test_a_row_whose_plate_the_gate_read_is_the_vehicles_too(
    site: Site, process: str, note: str
) -> None:
    """The recorder says "camera" for the gate's own read, and the gate's CCTV photo says OK."""
    visit = await site.raised(GOES + 4, A) if process == "YES" else None
    event = await site.loop(
        GOES + 6, GOES + 12, process=process, opened_by="PASS" if visit else "NOT_APP",
        seen_by=["loop", "camera"], visit_id=visit, plate=A, plate_by="camera", photo_note=note,
    )  # fmt: skip
    site.record(a_minute(drive(WAY_IN)))
    await site.work()
    row = await site.one()
    assert (row.id, row.data["process"], row.data["photo_note"]) == (event, process, "OK")
    assert [p.event_id for p in await site.photos()] == [event]


# --- what the log says ---------------------------------------------------------------------------


async def test_the_log_tells_of_each_vehicle_and_each_change(
    site: Site, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO, "spbe_edge")
    seen = await site.loop(COMES + 2, GOES - 1)
    nobody = await site.loop(COMES + 200, GOES + 200)
    site.record(a_minute(drive(WAY_IN)))
    site.record(road(480), start=60)
    await site.work()
    said = [line for line in caplog.messages if "event " in line]
    assert [str(seen) in line for line in said] == [True, False]
    assert "way IN" in said[0] and "2 pictures, 2 equal reads, NO -> NO" in said[0]
    assert str(nobody) in said[1] and "NO -> UNKNOWN NO_VEHICLE" in said[1]
    assert A not in caplog.text


async def test_the_log_tells_once_when_the_camera_is_blind(
    site: Site, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO, "spbe_edge")
    night = [np.zeros((180, 320, 3), np.uint8)] * 60
    for i, shots in enumerate((road(60), a_minute(drive(WAY_IN)), night, night, road(60))):
        site.write(60 * i, shots)
    await site.work()
    said = [line.split(": ")[1].split(",")[0] for line in caplog.messages if "T05:0" in line]
    assert [w for w in said if "event" not in w] == [
        "the empty road is not known", "sees the road again",
        "too dark to see a vehicle", "sees the road again",
    ]  # fmt: skip


async def test_the_log_tells_once_when_it_is_behind_and_when_not(
    site: Site, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO, "spbe_edge")
    for second in range(0, 3600, 600):
        site.write(second, road(600))
    site.clock = site.worker.clock = FakeClock(at(3800))
    await site.alive(100)  # the edge is down: nothing may be read
    await site.work()
    await site.work()
    assert [ln for ln in caplog.messages if "behind" in ln] == [
        "evidence: 53 minutes behind, 6 files"
    ]
    await site.alive(3790)
    await site.work()
    assert caplog.messages.count("evidence: caught up") == 1

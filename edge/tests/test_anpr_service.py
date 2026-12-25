"""The lanes' plate read on the bus (SPEC-EDGE §5): read again and again while a pass is
identifying, the first plate published once for that pass; each lane's camera open from startup."""

import asyncio
import dataclasses
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pytest
from helpers import ListSource

from spbe_edge.bus import Bus
from spbe_edge.clock import FakeClock
from spbe_edge.config import CameraConfig, load_config
from spbe_edge.devices.base import FrameSource, Image
from spbe_edge.devices.camera import CameraRegistry
from spbe_edge.evidence import try_path
from spbe_edge.topics import ANPR, ANPR_PENDING, ANPR_TRY, STATE, LaneSnapshot, LaneVehicle
from spbe_edge.vision.anpr import service as service_mod
from spbe_edge.vision.anpr.area import ReadArea
from spbe_edge.vision.anpr.base import PlateBox
from spbe_edge.vision.anpr.fakes import FakeDetector, FakeOcr
from spbe_edge.vision.anpr.plate_rules import Plate, normalize
from spbe_edge.vision.anpr.service import AnprService

BOX = PlateBox((10, 10, 100, 40), 0.9)


class LateDetector:
    """Finds no plate until `found` is set: the truck is not in view yet."""

    def __init__(self) -> None:
        self.found = False
        self.calls = 0

    def detect(self, img: Image) -> list[PlateBox]:
        self.calls += 1
        return [BOX] if self.found else []


CFG = load_config(Path(__file__).parents[1] / "config.example.yaml")
T0 = datetime(2026, 11, 4, 3, 0, tzinfo=UTC)


def lane(state: str, attempt: uuid.UUID | None) -> LaneSnapshot:
    return LaneSnapshot(
        lane="IN-1",
        direction="IN",
        state=state,
        since=T0,
        attempt_id=attempt,
        flow=None,
        vehicle=None,
        rfid_epc=None,
        plate=None,
        document=None,
        crew=None,
        face=None,
        hold=None,
        can_allow=False,
        flags=[],
        barrier="closed",
        visit_id=None,
        voice_epoch="0" * 32,
    )


async def test_a_pass_gets_one_plate_read_as_it_starts_identifying() -> None:
    bus = Bus()
    camera = ListSource([np.full((120, 160, 3), i, np.uint8) for i in range(5)])
    detector = FakeDetector([PlateBox((10, 10, 100, 40), 0.9)])
    cameras = CameraRegistry(lambda _cfg: camera)
    service = AnprService(
        CFG, detector, FakeOcr([("B 9123 KXA", 0.95)]), cameras, bus, FakeClock(T0)
    )
    first, second = uuid.uuid4(), uuid.uuid4()
    with bus.subscribe("IN-1", ANPR) as reads:
        task = asyncio.create_task(service.run())
        await asyncio.sleep(0.05)  # subscribed to the lanes' state
        bus.publish("IN-1", STATE, lane("IDENTIFYING", first))
        bus.publish("IN-1", STATE, lane("IDENTIFYING", first))  # the same pass, shown again
        read = await asyncio.wait_for(reads.get(), timeout=5)
        bus.publish("IN-1", STATE, lane("DOC_CHECK", first))
        bus.publish("IN-1", STATE, lane("IDENTIFYING", second))
        next_read = await asyncio.wait_for(reads.get(), timeout=5)
        task.cancel()

    assert (read.plate, read.conf, read.attempt_id) == ("B 9123 KXA", 0.95, first)
    assert next_read.attempt_id == second
    assert reads.empty()


def _service(
    detector: LateDetector, bus: Bus, cameras: CameraRegistry, ready: asyncio.Event | None = None
) -> AnprService:
    ocr = FakeOcr([("B 9123 KXA", 0.95)])
    return AnprService(
        CFG, detector, ocr, cameras, bus, FakeClock(T0), lambda ln: ln.anpr_camera, ready
    )


def _still_camera() -> CameraRegistry:
    frame = np.zeros((120, 160, 3), np.uint8)
    return CameraRegistry(lambda _cfg: ListSource([frame]))


async def test_a_plate_not_in_view_yet_is_read_again_until_it_shows_then_published_once(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(service_mod, "RETRY_GAP_S", 0.01)
    bus, detector = Bus(), LateDetector()
    attempt = uuid.uuid4()
    with bus.subscribe("IN-1", ANPR) as reads:
        task = asyncio.create_task(_service(detector, bus, _still_camera()).run())
        await asyncio.sleep(0.05)
        bus.publish("IN-1", STATE, lane("IDENTIFYING", attempt))  # the tag came first
        await asyncio.sleep(0.2)
        tried = detector.calls
        detector.found = True  # the truck moves into view
        read = await asyncio.wait_for(reads.get(), timeout=5)
        await asyncio.sleep(0.2)  # still identifying: no second read, no second publish
        task.cancel()

    assert tried > CFG.anpr.vote_frames  # more than one read before the plate showed
    assert (read.plate, read.attempt_id) == ("B 9123 KXA", attempt)
    assert reads.empty()


async def test_no_plate_is_read_once_the_pass_is_at_the_face_check(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(service_mod, "RETRY_GAP_S", 0.01)
    bus, detector = Bus(), LateDetector()
    attempt = uuid.uuid4()
    with bus.subscribe("IN-1", ANPR) as reads:
        task = asyncio.create_task(_service(detector, bus, _still_camera()).run())
        await asyncio.sleep(0.05)
        bus.publish("IN-1", STATE, lane("IDENTIFYING", attempt))
        await asyncio.sleep(0.1)
        bus.publish("IN-1", STATE, lane("DOC_CHECK", attempt))  # decided on the tag alone
        reading = detector.calls
        await asyncio.sleep(0.1)
        went_on = detector.calls > reading  # for the Developer's record beside the tag
        bus.publish("IN-1", STATE, lane("FACE_CHECK", attempt))  # which needs the CPU
        await asyncio.sleep(0.05)
        stopped_at = detector.calls
        detector.found = True  # too late for that pass
        await asyncio.sleep(0.2)
        task.cancel()

    assert reads.empty() and went_on
    assert detector.calls == stopped_at  # the reading stopped at the face check


async def test_each_lanes_plate_camera_opens_at_startup_once_the_page_rows_are_in() -> None:
    opened: list[CameraConfig] = []

    def open_fn(cfg: CameraConfig) -> FrameSource:
        opened.append(cfg)
        return ListSource([])

    ready = asyncio.Event()
    task = asyncio.create_task(
        _service(LateDetector(), Bus(), CameraRegistry(open_fn), ready).run()
    )
    await asyncio.sleep(0.05)
    before = list(opened)  # the page's rows not loaded: the config camera must not open
    ready.set()
    await asyncio.sleep(0.05)  # no vehicle, no tablet: opened all the same
    task.cancel()

    assert before == []
    assert sorted(c.url for c in opened) == sorted(ln.anpr_camera.url for ln in CFG.lanes)


class BrokenSnapshot:
    """A camera whose picture cannot be fetched (web port closed, wrong password)."""

    def __init__(self) -> None:
        self.calls = 0

    def latest(self) -> tuple[Image, datetime] | None:
        return None

    async def frames(self, n: int, interval_ms: int) -> list[tuple[Image, datetime]]:
        self.calls += 1
        raise ConnectionError("no picture")


async def _one_read(service: AnprService, bus: Bus) -> str:
    with bus.subscribe("IN-1", ANPR) as reads:
        task = asyncio.create_task(service.run())
        await asyncio.sleep(0.05)
        bus.publish("IN-1", STATE, lane("IDENTIFYING", uuid.uuid4()))
        read = await asyncio.wait_for(reads.get(), timeout=5)
        task.cancel()
    return read.plate


async def test_the_plate_is_read_on_the_camera_s_picture_when_it_has_one() -> None:
    bus = Bus()
    picture = ListSource([np.full((120, 160, 3), 7, np.uint8)])
    stream = ListSource([])  # gives nothing: a read off the stream would never publish
    detector = FakeDetector([BOX])
    service = AnprService(
        CFG, detector, FakeOcr([("B 9123 KXA", 0.95)]), CameraRegistry(lambda _c: stream),
        bus, FakeClock(T0), snapshot_for=lambda ln: picture if ln.id == "IN-1" else None,
    )  # fmt: skip

    assert await _one_read(service, bus) == "B 9123 KXA"


async def test_no_picture_falls_back_to_the_stream_in_the_same_read() -> None:
    bus, broken = Bus(), BrokenSnapshot()
    stream = ListSource([np.full((120, 160, 3), 7, np.uint8)])
    service = AnprService(
        CFG, FakeDetector([BOX]), FakeOcr([("B 9123 KXA", 0.95)]),
        CameraRegistry(lambda _c: stream), bus, FakeClock(T0), snapshot_for=lambda _ln: broken,
    )  # fmt: skip

    assert await _one_read(service, bus) == "B 9123 KXA"
    assert broken.calls == 1  # the first read already used the stream: no wait for a retry


class FakeFallback:
    """Claude's read of one frame per try: the try's answer (the last one repeats) after
    `delay_s`; an exception answer is raised, a None or non-plate answer is no plate."""

    def __init__(self, *answers: str | Exception | None, delay_s: float = 0.0) -> None:
        self.answers, self.delay_s = answers, delay_s
        self.calls = 0
        self.cancelled = False

    async def read(self, img: Image) -> tuple[Plate, str] | None:
        answer = self.answers[min(self.calls, len(self.answers) - 1)]
        self.calls += 1
        try:
            await asyncio.sleep(self.delay_s)
        except asyncio.CancelledError:
            self.cancelled = True
            raise
        if isinstance(answer, Exception):
            raise answer
        plate = normalize(answer) if answer else None
        return (plate, answer) if plate and answer else None


CLAUDE = CFG.anpr.claude.model_copy(update={"retry_gap_s": 0.01})
FAST = CFG.model_copy(update={"anpr": CFG.anpr.model_copy(update={"claude": CLAUDE})})


def _blind_service(
    bus: Bus, fallback: FakeFallback | None, detector: LateDetector | None = None
) -> AnprService:
    """The local ANPR finds no plate (until `detector.found` is set)."""
    return AnprService(
        FAST, detector or LateDetector(), FakeOcr([("B 9123 KXA", 0.95)]), _still_camera(), bus,
        FakeClock(T0), fallback=fallback,
    )  # fmt: skip


async def test_claude_reads_the_plate_the_local_anpr_missed_and_it_is_published_once(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(service_mod, "RETRY_GAP_S", 0.01)
    bus, fallback = Bus(), FakeFallback("B 9123 KXA")
    attempt = uuid.uuid4()
    with bus.subscribe("IN-1", ANPR) as reads:
        task = asyncio.create_task(_blind_service(bus, fallback).run())
        await asyncio.sleep(0.05)
        bus.publish("IN-1", STATE, lane("IDENTIFYING", attempt))
        read = await asyncio.wait_for(reads.get(), timeout=5)
        await asyncio.sleep(0.2)  # still identifying: no second read
        task.cancel()

    assert (read.plate, read.conf, read.attempt_id) == ("B 9123 KXA", 0.0, attempt)
    assert read.raw_text.startswith("claude:")
    assert fallback.calls == 1  # one frame to Claude per pass
    assert reads.empty()


async def test_read_once_answers_claude_s_plate_for_baca_plat_lagi(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """ "Baca plat lagi" (api/lanes.py) reads like IDENTIFYING: Claude too, not local alone."""
    monkeypatch.setattr(service_mod, "RETRY_GAP_S", 0.01)
    bus, fallback = Bus(), FakeFallback("B 9123 KXA")
    with bus.subscribe("IN-1", ANPR) as reads:
        got = await _blind_service(bus, fallback).read_once(FAST.lanes[0], uuid.uuid4())

    assert got == ("B 9123 KXA", 0.0, "claude:B 9123 KXA")
    assert reads.empty()  # the caller decides; nothing published


async def test_claude_s_first_try_reads_the_stream_when_the_picture_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A failed picture used to cost Claude a try (pc-spbe-01 IN-1, 2026-12-21): now the same try
    sends the stream's frame."""
    monkeypatch.setattr(service_mod, "RETRY_GAP_S", 0.01)
    bus, fallback, broken = Bus(), FakeFallback("B 9123 KXA"), BrokenSnapshot()
    service = AnprService(
        FAST, LateDetector(), FakeOcr([("B 9123 KXA", 0.95)]), _still_camera(), bus,
        FakeClock(T0), snapshot_for=lambda _ln: broken, fallback=fallback,
    )  # fmt: skip

    assert await _one_read(service, bus) == "B 9123 KXA"
    assert fallback.calls == 1  # the first try, not a wasted one


async def test_a_dark_plate_camera_is_logged_as_no_picture_and_claude_is_not_called(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Camera 192.168.1.64 off (pc-spbe-01, 2026-12-22): the log said IndexError."""
    service = AnprService(
        FAST, LateDetector(), FakeOcr([]), CameraRegistry(lambda _c: ListSource([])), Bus(),
        FakeClock(T0), fallback=(fallback := FakeFallback("B 9123 KXA")),
    )  # fmt: skip

    got = await service.read_once(FAST.lanes[0], uuid.uuid4())

    assert got is None
    assert fallback.calls == 0
    assert "the plate camera sent no picture" in caplog.text
    assert "IndexError" not in caplog.text


async def test_claude_tries_a_fresh_frame_after_a_no_plate_answer(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(service_mod, "RETRY_GAP_S", 0.01)
    bus, fallback = Bus(), FakeFallback("NONE", "B 9123 KXA")
    attempt = uuid.uuid4()
    with bus.subscribe("IN-1", ANPR) as reads:
        task = asyncio.create_task(_blind_service(bus, fallback).run())
        await asyncio.sleep(0.05)
        bus.publish("IN-1", STATE, lane("IDENTIFYING", attempt))
        read = await asyncio.wait_for(reads.get(), timeout=5)
        await asyncio.sleep(0.2)
        task.cancel()

    assert (read.plate, read.attempt_id, read.raw_text) == (
        "B 9123 KXA",
        attempt,
        "claude:B 9123 KXA",
    )
    assert fallback.calls == 2
    assert reads.empty()


async def test_claude_stops_at_max_tries_and_the_lane_is_no_longer_pending(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(service_mod, "RETRY_GAP_S", 0.01)
    bus, fallback = Bus(), FakeFallback(RuntimeError("timeout"), None)  # an error is a try too
    attempt = uuid.uuid4()
    with bus.subscribe("IN-1", ANPR) as reads, bus.subscribe("IN-1", ANPR_PENDING) as pending:
        task = asyncio.create_task(_blind_service(bus, fallback).run())
        await asyncio.sleep(0.05)
        bus.publish("IN-1", STATE, lane("IDENTIFYING", attempt))
        on = await asyncio.wait_for(pending.get(), timeout=5)
        off = await asyncio.wait_for(pending.get(), timeout=5)
        await asyncio.sleep(0.2)  # the local reads go on, Claude is not asked again
        task.cancel()

    assert (on.pending, off.pending) == (True, False)
    assert fallback.calls == CFG.anpr.claude.max_tries == 3
    assert pending.empty()
    assert reads.empty()


async def test_a_local_read_mid_series_ends_claude_s_tries_and_wins_without_an_answer(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(service_mod, "RETRY_GAP_S", 0.01)
    bus, fallback, detector = Bus(), FakeFallback(None, delay_s=1.0), LateDetector()
    with bus.subscribe("IN-1", ANPR) as reads, bus.subscribe("IN-1", ANPR_PENDING) as pending:
        task = asyncio.create_task(_blind_service(bus, fallback, detector).run())
        await asyncio.sleep(0.05)
        bus.publish("IN-1", STATE, lane("IDENTIFYING", uuid.uuid4()))
        await asyncio.sleep(0.15)  # Claude still on its first try
        detector.found = True
        read = await asyncio.wait_for(reads.get(), timeout=5)
        await asyncio.sleep(0.05)
        task.cancel()

    assert (read.plate, read.conf) == ("B 9123 KXA", 0.95)
    assert fallback.cancelled
    assert [pending.get_nowait().pending for _ in range(4)] == [True, False, True, False]
    assert pending.empty() and reads.empty()


async def _compared(
    local: str, claude: FakeFallback, tag: str = "", identify_s: float = 10
) -> tuple[str, float, str] | None:
    """The local ANPR reads `local` at once; Claude's first call is its check of that plate."""
    timeouts = FAST.timeouts.model_copy(update={"identify_s": identify_s})
    service = AnprService(
        FAST.model_copy(update={"timeouts": timeouts}), FakeDetector([BOX]),
        FakeOcr([(local, 0.95)]), _still_camera(), Bus(), FakeClock(T0), fallback=claude,
        _tagged={"IN-1": tag},
    )  # fmt: skip
    return await service.read_once(FAST.lanes[0], uuid.uuid4())


@pytest.mark.parametrize("tag", ["", "D8600FW", "B1234XY"])
async def test_claude_s_plate_wins_when_the_local_read_differs(tag: str) -> None:
    """W read as H (pc-spbe-01, 2026-12-24): without a tag, and with a tag neither read."""
    got = await _compared("D 8600 FH", FakeFallback("D 8600 FW", delay_s=0.1), tag)
    assert got == ("D 8600 FW", 0.0, "claude:D 8600 FW")


async def test_the_same_plate_from_both_is_the_local_read() -> None:
    got = await _compared("B 9123 KXA", FakeFallback("B 9123 KXA", delay_s=0.1))
    assert got == ("B 9123 KXA", 0.95, "B 9123 KXA")


async def test_a_local_read_of_the_tag_s_plate_waits_for_nobody() -> None:
    started = time.monotonic()
    got = await _compared("B 9123 KXA", FakeFallback("D 8600 FW", delay_s=5), "B9123KXA")
    assert got is not None and got[0] == "B 9123 KXA"
    assert time.monotonic() - started < 2


@pytest.mark.parametrize("claude", [FakeFallback(ConnectionError()), FakeFallback(None)])
async def test_offline_or_unreadable_for_claude_keeps_the_local_read(claude: FakeFallback) -> None:
    got = await _compared("B 9123 KXA", claude)
    assert got is not None and got[0] == "B 9123 KXA"


async def test_a_slow_claude_never_costs_the_pass_its_local_read() -> None:
    """The local read is given out before identify_s ends, when the lane itself gives up."""
    started = time.monotonic()
    got = await _compared("B 9123 KXA", FakeFallback("D 8600 FW", delay_s=9), identify_s=1.5)
    assert got is not None and got[0] == "B 9123 KXA"
    assert time.monotonic() - started < 1.4


async def test_a_plate_from_claude_waits_for_a_local_read_of_the_tag_s() -> None:
    service = AnprService(
        FAST, FakeDetector([BOX]), SlowOcr(0.3, "D 8600 FW"), _still_camera(), Bus(),
        FakeClock(T0), fallback=FakeFallback("D 8600 FH"), _tagged={"IN-1": "D8600FW"},
    )  # fmt: skip
    got = await service.read_once(FAST.lanes[0], uuid.uuid4())
    assert got is not None and got[0] == "D 8600 FW"


async def test_a_kept_local_read_of_the_tag_s_plate_does_not_undo_claude_s_live_one() -> None:
    """The tag moved to the truck behind its own: only a live frame may side with the tag."""
    service = AnprService(
        FAST, FakeDetector([BOX]), FakeOcr([("PERTAMINA", 0.95), ("B 9123 KXA", 0.95)]),
        _still_camera(), Bus(), FakeClock(T0), fallback=FakeFallback("D 8401 LC"),
        _tagged={"IN-1": "B9123KXA"},
    )  # fmt: skip
    kept = [np.full((120, 160, 3), 1, np.uint8)]
    got = await service.read_once(FAST.lanes[0], uuid.uuid4(), kept)
    assert got is not None and got[0] == "D 8401 LC"


async def test_claude_checks_a_local_read_on_a_close_up_and_reads_whole_frames_itself() -> None:
    class SeenShapes:
        shapes = list[tuple[int, ...]]()

        async def read(self, img: Image) -> tuple[Plate, str] | None:
            self.shapes.append(img.shape)
            return None

    service = AnprService(
        FAST, FakeDetector([BOX]), SlowOcr(0.2), _still_camera(), Bus(), FakeClock(T0),
        fallback=(seen := SeenShapes()),
    )  # fmt: skip
    await service.read_once(FAST.lanes[0], uuid.uuid4())

    # the plate's box (10, 10, 100, 40) with 40 px around, cut at the frame's edges: 150 x 90
    assert seen.shapes[-1] == (384, 640, 3)
    assert set(seen.shapes[:-1]) == {(120, 160, 3)}


async def test_claude_s_read_is_cancelled_when_the_pass_moves_on(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(service_mod, "RETRY_GAP_S", 0.01)
    bus, fallback = Bus(), FakeFallback("B 9123 KXA", delay_s=5)
    attempt = uuid.uuid4()
    with bus.subscribe("IN-1", ANPR) as reads:
        task = asyncio.create_task(_blind_service(bus, fallback).run())
        await asyncio.sleep(0.05)
        bus.publish("IN-1", STATE, lane("IDENTIFYING", attempt))
        await asyncio.sleep(0.1)
        bus.publish("IN-1", STATE, lane("FACE_CHECK", attempt))  # decided on the tag alone
        await asyncio.sleep(0.1)
        task.cancel()

    assert fallback.calls == 1
    assert fallback.cancelled
    assert reads.empty()


async def test_the_lane_is_told_claude_is_reading_until_the_call_ends(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(service_mod, "RETRY_GAP_S", 0.01)
    bus, fallback = Bus(), FakeFallback("B 9123 KXA", delay_s=0.1)
    attempt = uuid.uuid4()
    with bus.subscribe("IN-1", ANPR_PENDING) as pending:
        task = asyncio.create_task(_blind_service(bus, fallback).run())
        await asyncio.sleep(0.05)
        bus.publish("IN-1", STATE, lane("IDENTIFYING", attempt))
        on = await asyncio.wait_for(pending.get(), timeout=5)
        off = await asyncio.wait_for(pending.get(), timeout=5)
        task.cancel()

    assert (on.attempt_id, on.pending) == (attempt, True)
    assert (off.attempt_id, off.pending) == (attempt, False)


class SlowOcr(FakeOcr):
    """A site PC's Celeron: every plate takes `delay_s` of CPU to read."""

    def __init__(self, delay_s: float, plate: str = "B 9123 KXA") -> None:
        super().__init__([(plate, 0.95)])
        self.delay_s = delay_s

    def read(self, crop: Image) -> tuple[str, float]:
        time.sleep(self.delay_s)  # in the executor thread, as the real OCR
        return super().read(crop)


async def test_claude_reads_alongside_a_slow_local_read_and_wins(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(service_mod, "RETRY_GAP_S", 0.01)
    bus, fallback = Bus(), FakeFallback("D 8783 FW")
    attempt = uuid.uuid4()
    service = AnprService(
        FAST, FakeDetector([BOX]), SlowOcr(1.0), _still_camera(), bus, FakeClock(T0),
        fallback=fallback,
    )  # fmt: skip
    with bus.subscribe("IN-1", ANPR) as reads:
        task = asyncio.create_task(service.run())
        await asyncio.sleep(0.05)
        bus.publish("IN-1", STATE, lane("IDENTIFYING", attempt))
        read = await asyncio.wait_for(reads.get(), timeout=0.5)  # before the local read ends
        task.cancel()

    assert (read.plate, read.raw_text) == ("D 8783 FW", "claude:D 8783 FW")
    assert fallback.calls == 1


async def test_a_lane_reads_one_frame_a_try_whatever_vote_frames_says() -> None:
    bus, detector = Bus(), LateDetector()
    detector.found = True
    with bus.subscribe("IN-1", ANPR) as reads:
        task = asyncio.create_task(_service(detector, bus, _still_camera()).run())
        await asyncio.sleep(0.05)
        bus.publish("IN-1", STATE, lane("IDENTIFYING", uuid.uuid4()))
        await asyncio.wait_for(reads.get(), timeout=5)
        task.cancel()

    assert CFG.anpr.vote_frames > 1
    assert detector.calls == 1


class ShapeDetector(LateDetector):
    def __init__(self) -> None:
        super().__init__()
        self.found, self.shapes = True, list[tuple[int, ...]]()

    def detect(self, img: Image) -> list[PlateBox]:
        self.shapes.append(img.shape)
        return super().detect(img)


async def test_a_lane_reads_only_its_camera_s_read_area() -> None:
    bus, detector = Bus(), ShapeDetector()
    area = ReadArea(x=0.5, y=0.5, w=0.5, h=0.5)
    svc = dataclasses.replace(_service(detector, bus, _still_camera()), area_for=lambda ln: area)
    with bus.subscribe("IN-1", ANPR) as reads:
        task = asyncio.create_task(svc.run())
        await asyncio.sleep(0.05)
        bus.publish("IN-1", STATE, lane("IDENTIFYING", uuid.uuid4()))
        await asyncio.wait_for(reads.get(), timeout=5)
        task.cancel()

    assert detector.shapes == [(60, 80, 3)]  # the 120x160 frame's bottom-right quarter


class PlateByFrame:
    """Claude for the kept-frame tests: the plate painted as the frame's first pixel."""

    def __init__(self, plates: dict[int, str]) -> None:
        self.plates, self.seen = plates, list[int]()

    async def read(self, img: Image) -> tuple[Plate, str] | None:
        await asyncio.sleep(0)
        shade = int(img[0, 0, 0])
        self.seen.append(shade)
        plate = normalize(self.plates.get(shade, ""))
        return (plate, plate.display) if plate else None


class DriveBy(ListSource):
    """latest() hands out the frames in turn, then the last one for good: the stopped truck."""


async def _drive_up(
    monkeypatch: pytest.MonkeyPatch, plates: dict[int, str], tag: str, claude: bool = True
) -> tuple[list[str], list[int]]:
    """Frames 1..4 go by before the tag of `tag` is read; after it the camera shows frame 9."""
    monkeypatch.setattr(service_mod, "RETRY_GAP_S", 0.01)
    monkeypatch.setattr(service_mod, "KEPT_EVERY_S", 0.02)
    cam = DriveBy([np.full((120, 160, 3), i, np.uint8) for i in (1, 2, 3, 4)])
    bus, reader = Bus(), PlateByFrame(plates)
    timeouts = FAST.timeouts.model_copy(update={"identify_s": 0.5})
    service = AnprService(
        FAST.model_copy(update={"timeouts": timeouts}), LateDetector(), FakeOcr([]),
        CameraRegistry(lambda _c: cam), bus, FakeClock(T0), fallback=reader if claude else None,
    )  # fmt: skip
    attempt, out = uuid.uuid4(), list[str]()
    vehicle = LaneVehicle(id=uuid.uuid4(), plate=tag, type="AGENT_TRUCK")
    with bus.subscribe("IN-1", ANPR) as reads:
        task = asyncio.create_task(service.run())
        while len(service._kept.get("IN-1", ())) < 5:  # noqa: ASYNC110
            await asyncio.sleep(0.01)
        cam.play([np.full((120, 160, 3), 9, np.uint8)])
        snap = lane("IDENTIFYING", attempt).model_copy(update={"vehicle": vehicle})
        bus.publish("IN-1", STATE, snap)
        try:
            out.append((await asyncio.wait_for(reads.get(), timeout=1)).plate)
        except TimeoutError:
            pass
        task.cancel()
    return out, reader.seen


async def test_a_plate_seen_only_before_the_tag_confirms_the_tag(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    got, _ = await _drive_up(monkeypatch, {3: "D 8265 FE"}, tag="D 8265 FE")
    assert got == ["D 8265 FE"]


async def test_the_truck_before_in_a_kept_frame_is_no_read(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Two trucks 8 s apart (pc-spbe-01, 2026-12-23 06:24): the first one's plate, still in the
    kept frames, must not raise PLATE_RFID_MISMATCH on the second."""
    got, seen = await _drive_up(monkeypatch, {3: "D 8401 LC"}, tag="D 8265 FE")
    assert 3 in seen and got == []


async def test_a_live_frame_still_contradicts_the_tag(monkeypatch: pytest.MonkeyPatch) -> None:
    got, _ = await _drive_up(monkeypatch, {9: "D 8401 LC"}, tag="D 8265 FE")
    assert got == ["D 8401 LC"]


async def test_a_live_plate_wins_over_a_kept_frame_of_the_tags_truck(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A tag moved to the truck behind its own: the kept frame of the first truck must not pass
    the second one."""
    plates = {3: "D 8265 FE", 9: "D 8401 LC"}
    got, _ = await _drive_up(monkeypatch, plates, tag="D 8265 FE")
    assert got == ["D 8401 LC"]


async def test_the_kept_frames_go_when_the_truck_has_passed() -> None:
    bus = Bus()
    service = _service(LateDetector(), bus, _still_camera())
    task = asyncio.create_task(service.run())
    await asyncio.sleep(0.05)
    bus.publish("IN-1", STATE, lane("IDENTIFYING", uuid.uuid4()))
    await asyncio.sleep(0.02)
    service._kept["IN-1"].append(np.zeros((2, 2, 3), np.uint8))
    bus.publish("IN-1", STATE, lane("IDLE", None))
    await asyncio.sleep(0.05)
    task.cancel()
    assert not service._kept["IN-1"]


async def test_the_local_read_takes_a_kept_frame_too() -> None:
    service = AnprService(
        CFG, FakeDetector([BOX]), FakeOcr([("D 8401 LC", 0.95), ("B 9123 KXA", 0.95)]),
        CameraRegistry(lambda _c: ListSource([])), Bus(), FakeClock(T0),
        _tagged={"IN-1": "B9123KXA"},
    )  # fmt: skip
    kept = [np.full((120, 160, 3), i, np.uint8) for i in (1, 2)]
    got = await service.read_once(CFG.lanes[0], uuid.uuid4(), kept)
    assert got is not None and got[0] == "B 9123 KXA"  # not the truck before


async def test_every_picture_tried_is_told_with_what_was_read_and_kept(tmp_path: Path) -> None:
    bus, attempt = Bus(), uuid.uuid4()
    evidence = CFG.evidence.model_copy(update={"dir": str(tmp_path)})
    cfg = CFG.model_copy(update={"evidence": evidence})
    camera = ListSource([np.full((120, 160, 3), i, np.uint8) for i in range(5)])
    ocr = FakeOcr([("PERTAMINA", 0.95), ("PERTAMINA", 0.95), ("B 9123 KXA", 0.95)])
    service = AnprService(
        cfg, FakeDetector([BOX]), ocr, CameraRegistry(lambda _cfg: camera), bus, FakeClock(T0)
    )
    with bus.subscribe("IN-1", ANPR_TRY) as told:
        got = await service.read_once(CFG.lanes[0], attempt)
    tries = [told.get_nowait() for _ in range(told.qsize())]

    assert got is not None and tries[-1].plate == "B 9123 KXA"
    assert tries[0].n == 1 and "PERTAMINA" in tries[0].text
    await asyncio.get_running_loop().shutdown_default_executor()  # the pictures are written there
    assert all(try_path(tmp_path, attempt, t.n).is_file() for t in tries)

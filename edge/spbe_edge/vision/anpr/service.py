"""The plate read of the gate lanes (SPEC-EDGE §5): while a pass is IDENTIFYING, the lane's ANPR
camera is read one frame at a time (pipeline.py), again and again until a plate shows up, with
Claude reading alongside when enabled; the first plate is published on `anpr` for that pass. Each
lane's camera is kept open from startup, so the first vehicle after a restart already has frames.
The stream's last seconds are kept too: a truck's plate faces the camera while it drives up, often
2-3 s before its tag is read (pc-spbe-01, 2026-12-23). Trucks follow each other within 8 s, so a
kept frame may show the one before: it can only confirm the tag's plate, never contradict it."""

import asyncio
import contextlib
import logging
import uuid
from collections import deque
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from spbe_edge.bus import Bus
from spbe_edge.clock import Clock
from spbe_edge.config import CameraConfig, LaneConfig, Settings
from spbe_edge.devices.base import FrameSource, Image
from spbe_edge.devices.camera import CameraRegistry
from spbe_edge.devices.snapshot import PictureOrStream
from spbe_edge.topics import ANPR, ANPR_PENDING, STATE, AnprPending, AnprRead
from spbe_edge.vision.anpr.area import ReadArea, within
from spbe_edge.vision.anpr.base import PlateDetector, PlateOcr
from spbe_edge.vision.anpr.claude import PlateFallback
from spbe_edge.vision.anpr.pipeline import PlateRead, read_plate
from spbe_edge.vision.anpr.plate_rules import Plate, normalize

log = logging.getLogger(__name__)
RETRY_GAP_S = 0.3  # between two reads of one pass: the OCR runs on the CPU
KEPT_EVERY_S = 1.0  # one stream frame a second is kept
KEPT_FRAMES = 6  # ~11 MB each at 2560x1440
KEEP_OPEN_S = 5.0  # how soon a camera changed on the Kamera ANPR page is opened (RELOAD_S)


@dataclass(frozen=True)
class Still:
    """One kept frame as a FrameSource."""

    img: Image

    def latest(self) -> tuple[Image, datetime] | None:
        return self.img, datetime.now(UTC)

    async def frames(self, n: int, interval_ms: int) -> list[tuple[Image, datetime]]:
        return [(self.img, datetime.now(UTC))]


async def _first(*reads: Awaitable[tuple[Plate, str] | None]) -> tuple[Plate, str] | None:
    """The first answer that is a plate, the others cancelled; None once all found none."""
    tasks = [asyncio.ensure_future(r) for r in reads]
    try:
        for done in asyncio.as_completed(tasks):
            if (got := await done) is not None:
                return got
        return None
    finally:
        for t in tasks:
            t.cancel()


@dataclass(frozen=True)
class AnprService:
    cfg: Settings
    detector: PlateDetector
    ocr: PlateOcr
    cameras: CameraRegistry
    bus: Bus
    clock: Clock
    camera_for: Callable[[LaneConfig], CameraConfig] = lambda lane: lane.anpr_camera
    cameras_ready: asyncio.Event | None = None  # set once camera_for follows the page's DB rows
    # the camera's full-resolution still pictures, read before the stream; None: the stream only
    snapshot_for: Callable[[LaneConfig], FrameSource | None] = lambda lane: None
    fallback: PlateFallback | None = None  # one series of tries per pass, alongside the local read
    area_for: Callable[[LaneConfig], ReadArea | None] = lambda lane: None  # None: whole picture

    _kept: dict[str, deque[Image]] = field(default_factory=dict)  # lane -> its last seconds
    _tagged: dict[str, str] = field(default_factory=dict)  # lane -> its tag's vehicle's plate key

    async def run(self) -> None:
        """Read every lane's plate as its vehicles come, until cancelled."""
        async with asyncio.TaskGroup() as tasks:
            for lane in self.cfg.lanes:
                tasks.create_task(self._keep_open(lane))
                tasks.create_task(self._keep_frames(lane))
                tasks.create_task(self._watch(lane))

    async def _keep_open(self, lane: LaneConfig) -> None:
        """The lane's camera grabbing from startup on, and its new one after a page change."""
        if self.cameras_ready is not None:  # else the config's camera would open, never closed
            await self.cameras_ready.wait()
        while True:
            self.cameras.get(self.camera_for(lane))
            await asyncio.sleep(KEEP_OPEN_S)

    async def _keep_frames(self, lane: LaneConfig) -> None:
        """The stream's frames of the last KEPT_FRAMES seconds, for a pass that starts. Only an
        RTSP camera already open: reading a webcam would keep it on."""
        kept = self._kept.setdefault(lane.id, deque(maxlen=KEPT_FRAMES))
        while True:
            await asyncio.sleep(KEPT_EVERY_S)
            cfg = self.camera_for(lane)
            source = self.cameras.peek(cfg) if cfg.driver == "rtsp" else None
            newest = source.latest() if source is not None else None
            if newest is None:
                kept.clear()  # a camera that was away: what it saw before is too old
            else:
                kept.append(newest[0])

    async def _watch(self, lane: LaneConfig) -> None:
        seen: uuid.UUID | None = None
        reading: asyncio.Task[None] | None = None
        with self.bus.subscribe(lane.id, STATE) as states:
            try:
                async for snap in states:
                    key = normalize(snap.vehicle.plate) if snap.vehicle is not None else None
                    self._tagged[lane.id] = key.key if key is not None else ""
                    if snap.state == "IDLE" and seen is not None and lane.id in self._kept:
                        self._kept[lane.id].clear()  # the truck that just passed
                    if snap.state != "IDENTIFYING" or snap.attempt_id != seen:
                        if reading is not None:  # the pass moved on: its plate is no use now
                            reading.cancel()
                            reading = None
                    if snap.state == "IDENTIFYING" and snap.attempt_id not in (None, seen):
                        seen = snap.attempt_id
                        reading = asyncio.create_task(
                            self._read(lane, snap.attempt_id, self._before(lane))
                        )
            finally:
                if reading is not None:
                    reading.cancel()

    def _before(self, lane: LaneConfig) -> list[Image]:
        """The kept frames, newest first, without the newest: that one is as good as live."""
        return list(self._kept.get(lane.id, ()))[-2::-1]

    def _is_tags(self, lane: LaneConfig, key: str) -> bool:
        return key == self._tagged.get(lane.id)

    async def _read(
        self, lane: LaneConfig, attempt_id: uuid.UUID, before: Sequence[Image] = ()
    ) -> None:
        if (got := await self.read_once(lane, attempt_id, before)) is not None:
            self._publish(lane, attempt_id, *got)

    async def read_once(
        self, lane: LaneConfig, attempt_id: uuid.UUID, before: Sequence[Image] = ()
    ) -> tuple[str, float, str] | None:
        """The local reads and Claude's tries (self.fallback, up to anpr.claude.max_tries fresh
        frames) side by side from the start: the first plate wins, as (plate, conf, raw_text).
        Bounded by identify_s: the lane takes the tag's plate by then (plate_from_tag). Claude
        starts at once because a local read takes 2-7 s on a site PC's Celeron (pc-spbe-01,
        2026-12-22). `before`: frames from before the tag, which count only for the tag's own
        plate. Also "Baca plat lagi" (api/lanes.py reread_plate)."""
        local = asyncio.create_task(self._read_local(lane, before))
        claude = (
            self._ask_claude(lane, attempt_id, self.fallback, before) if self.fallback else None
        )
        try:
            with contextlib.suppress(TimeoutError):
                async with asyncio.timeout(self.cfg.timeouts.identify_s):
                    waiting: set[asyncio.Task[Any]] = {local} if claude is None else {local, claude}
                    while waiting:
                        done, waiting = await asyncio.wait(
                            waiting, return_when=asyncio.FIRST_COMPLETED
                        )
                        if local in done:
                            r = local.result()
                            return r.plate, r.conf, r.raw_text
                        if claude in done and (got := claude.result()):
                            plate, answer = got
                            return plate.display, 0.0, f"claude:{answer}"
            return None
        finally:
            local.cancel()
            if claude is not None:
                claude.cancel()

    async def _read_local(self, lane: LaneConfig, before: Sequence[Image] = ()) -> PlateRead:
        """Reads one frame a try, again and again, until a plate shows up. One frame, not
        anpr.vote_frames: five took longer than identify_s on the Celeron, so no vote ever ended;
        the tag check (PLATE_RFID_MISMATCH) still catches a misread. A live frame and one
        of `before` take turns, the live one first: it may contradict the tag."""
        cfg = self.cfg.anpr.model_copy(update={"vote_frames": 1})
        failed, kept, turn = False, list(before), False  # a live frame first
        while True:
            old = kept.pop(0) if kept and turn else None
            turn = not turn
            try:
                detector = within(self.detector, self.area_for(lane))
                source = self._source(lane) if old is None else Still(old)
                r = await read_plate(source, detector, self.ocr, cfg)
            except Exception:  # a camera away: try again, logged once per pass
                if not failed:
                    log.exception("plate read failed on lane %s", lane.id)
                failed, r = True, None
            if r is not None and (old is None or self._is_tags(lane, r.key)):
                return r
            await asyncio.sleep(RETRY_GAP_S)

    def _source(self, lane: LaneConfig) -> FrameSource:
        """The camera's full-resolution pictures, falling back to the stream per read (a failed or
        resting picture); the stream alone for a lane without a picture camera."""
        stream = self.cameras.get(self.camera_for(lane))
        snap = self.snapshot_for(lane)
        return stream if snap is None else PictureOrStream(snap, stream)

    def _ask_claude(
        self,
        lane: LaneConfig,
        attempt_id: uuid.UUID,
        reader: PlateFallback,
        before: Sequence[Image] = (),
    ) -> asyncio.Task[tuple[Plate, str] | None]:
        """Claude's tries in the background, each on a fresh frame, until a plate or max_tries,
        and alongside them as many frames of `before`.
        The lane shows "pending" until the series ends, answered, failed or cancelled."""
        self.bus.publish(lane.id, ANPR_PENDING, AnprPending(attempt_id=attempt_id, pending=True))
        task = asyncio.create_task(
            _first(
                self._claude_tries(lane, reader, live := asyncio.Event()),
                self._claude_before(lane, reader, before, live),
            )
        )
        task.add_done_callback(
            lambda _t: self.bus.publish(
                lane.id, ANPR_PENDING, AnprPending(attempt_id=attempt_id, pending=False)
            )
        )
        return task

    async def _claude_tries(
        self, lane: LaneConfig, reader: PlateFallback, tried: asyncio.Event
    ) -> tuple[Plate, str] | None:
        """`tried` is set once the first live frame was read, whatever came of it."""
        cfg = self.cfg.anpr.claude
        for n in range(1, cfg.max_tries + 1):
            if n > 1:
                tried.set()
                await asyncio.sleep(cfg.retry_gap_s)
            try:  # a missing frame or a failed call counts as a try
                frames = await self._source(lane).frames(1, 0)
                if not frames:  # camera off or unreachable: said so, not as an IndexError
                    log.warning("claude try %d/%d on lane %s: the plate camera sent no picture",
                                n, cfg.max_tries, lane.id)  # fmt: skip
                    continue
                got = await reader.read(frames[0][0])
            except Exception as e:  # the type only: a camera URL in the text can hold its password
                log.warning("claude try %d/%d on lane %s failed: %s", n, cfg.max_tries, lane.id,
                            type(e).__name__)  # fmt: skip
                continue
            log.info("claude try %d/%d on lane %s: %s", n, cfg.max_tries, lane.id,
                     got[0].display if got else "no plate")  # fmt: skip
            if got is not None:
                return got
        tried.set()
        return None

    async def _claude_before(
        self,
        lane: LaneConfig,
        reader: PlateFallback,
        before: Sequence[Image],
        live_tried: asyncio.Event,
    ) -> tuple[Plate, str] | None:
        await live_tried.wait()  # a live plate that is not the tag's must win
        for img in before[: self.cfg.anpr.claude.max_tries]:
            try:
                got = await reader.read(img)
            except Exception as e:  # the type only, as in _claude_tries
                log.warning("claude on a frame before the tag, lane %s, failed: %s", lane.id,
                            type(e).__name__)  # fmt: skip
                continue
            if got is not None and self._is_tags(lane, got[0].key):
                log.info("claude on a frame before the tag, lane %s: %s", lane.id, got[0].display)
                return got
        return None

    def _publish(
        self, lane: LaneConfig, attempt_id: uuid.UUID, plate: str, conf: float, raw_text: str
    ) -> None:
        read = AnprRead(
            ts=self.clock.now(), plate=plate, conf=conf, raw_text=raw_text, attempt_id=attempt_id
        )
        self.bus.publish(lane.id, ANPR, read)

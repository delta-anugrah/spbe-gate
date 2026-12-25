"""The plate read of the gate lanes (SPEC-EDGE §5): while a pass is IDENTIFYING, the lane's ANPR
camera is read one frame at a time (pipeline.py), again and again until a plate shows up, with
Claude reading alongside when enabled; one plate is published on `anpr` for that pass, a local
read that is not the tag's plate only once Claude has checked it (read_once). Each lane's camera is
kept open from startup, so the first vehicle after a restart already has frames. The stream's last
seconds are kept too: a truck's plate faces the camera while it drives up, often 2-3 s before its
tag is read (pc-spbe-01, 2026-12-23). Trucks follow each other within 8 s, so a kept frame may show
the one before: it can only confirm the tag's plate, never contradict it."""

import asyncio
import contextlib
import logging
import uuid
from collections import deque
from collections.abc import Awaitable, Callable, Coroutine, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal, TypeVar

from spbe_edge.bus import Bus
from spbe_edge.clock import Clock
from spbe_edge.config import CameraConfig, LaneConfig, Settings
from spbe_edge.devices.base import FrameSource, Image
from spbe_edge.devices.camera import CameraRegistry
from spbe_edge.devices.snapshot import PictureOrStream
from spbe_edge.evidence import keep_try
from spbe_edge.topics import ANPR, ANPR_PENDING, ANPR_TRY, STATE, AnprPending, AnprRead, AnprTry
from spbe_edge.vision.anpr.area import ReadArea, within
from spbe_edge.vision.anpr.base import PlateDetector, PlateOcr
from spbe_edge.vision.anpr.claude import PlateFallback
from spbe_edge.vision.anpr.pipeline import FRAME_INTERVAL_MS, PlateRead, close_up, read_plate
from spbe_edge.vision.anpr.plate_rules import Plate, normalize

log = logging.getLogger(__name__)
T = TypeVar("T")
# DOC_CHECK too, for the Developer's tab Cek Kamera Plat; the face check needs the CPU
READS_IN = ("IDENTIFYING", "DOC_CHECK")
RETRY_GAP_S = 0.3  # between two reads of one pass: the OCR runs on the CPU
DECIDE_S = 1.0  # a plate waits for no second reader in the last second of identify_s
KEPT_EVERY_S = 1.0  # one stream frame a second is kept
KEPT_FRAMES = 6  # ~11 MB each at 2560x1440
TRIES_KEPT = 30  # a pass's tries told to the Developer; a truck held for long adds no more
TEXT_KEPT = 160  # characters of what one try read
KEEP_OPEN_S = 5.0  # how soon a camera changed on the Kamera ANPR page is opened (RELOAD_S)


@dataclass(frozen=True)
class Still:
    """One kept frame as a FrameSource."""

    img: Image

    def latest(self) -> tuple[Image, datetime] | None:
        return self.img, datetime.now(UTC)

    async def frames(self, n: int, interval_ms: int) -> list[tuple[Image, datetime]]:
        return [(self.img, datetime.now(UTC))]


@dataclass(frozen=True)
class Heard:
    """The OCR, remembering what it read: a text that is no plate says where the model fails."""

    ocr: PlateOcr
    texts: list[str] = field(default_factory=list)

    def read(self, crop: Image) -> tuple[str, float]:
        text, conf = self.ocr.read(crop)
        if text and text not in self.texts:
            self.texts.append(text)
        return text, conf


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


def _local_answer(r: PlateRead) -> tuple[str, float, str]:
    return r.plate, r.conf, r.raw_text


def _claude_answer(got: tuple[Plate, str]) -> tuple[str, float, str]:
    return got[0].display, 0.0, f"claude:{got[1]}"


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

    _tries: dict[str, tuple[uuid.UUID, int]] = field(default_factory=dict)  # lane -> pass, tries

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
                    if snap.state not in READS_IN or snap.attempt_id != seen:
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
        """The lane's plate as (plate, conf, raw_text), from the local reads and Claude's tries
        (self.fallback, up to anpr.claude.max_tries fresh frames) side by side from the start: a
        local read takes 2-7 s on a site PC's Celeron (pc-spbe-01, 2026-12-22). The tag's own
        plate wins at once, whoever read it. Any other local read is checked by Claude on the same
        plate, and Claude's answer wins when they differ (W read as H: 64 of 64 right against 44,
        2026-12-25); any other plate Claude's own tries found first waits for a local read of the
        tag's when there is a tag. No answer in time, or offline: the plate there is. Bounded by
        identify_s: the lane takes the tag's plate by then (plate_from_tag). `before`: frames from
        before the tag, which count only for the tag's own plate. Also "Baca plat lagi"
        (api/lanes.py reread_plate)."""
        ends = asyncio.get_running_loop().time() + self.cfg.timeouts.identify_s
        local = asyncio.create_task(self._read_local(lane, attempt_id, before))
        claude = (
            self._ask_claude(lane, attempt_id, self.fallback, before) if self.fallback else None
        )
        try:
            with contextlib.suppress(TimeoutError):
                async with asyncio.timeout_at(ends):
                    waiting: set[asyncio.Task[Any]] = {local} if claude is None else {local, claude}
                    while waiting:
                        done, waiting = await asyncio.wait(
                            waiting, return_when=asyncio.FIRST_COMPLETED
                        )
                        if local in done:
                            r, _ = local.result()
                            if claude is None or self._is_tags(lane, r.key):
                                return _local_answer(r)
                            got = await self._checked(lane, attempt_id, r, claude, ends)
                            return _claude_answer(got) if got else _local_answer(r)
                        if claude in done and (got := claude.result()):
                            if self._tagged.get(lane.id) and not self._is_tags(lane, got[0].key):
                                late = await self._in_time(local, ends)
                                # a kept frame may show the truck before: it contradicts nothing
                                if late and not late[1] and self._is_tags(lane, late[0].key):
                                    return _local_answer(late[0])
                            return _claude_answer(got)
            return None
        finally:
            local.cancel()
            if claude is not None:
                claude.cancel()

    async def _in_time(self, answer: Awaitable[T], ends: float) -> T | None:
        """The other reader's answer, waited for anpr.claude.timeout_s at most and never up to the
        lane's own identify_s: the plate already read must still reach the pass."""
        left = ends - DECIDE_S - asyncio.get_running_loop().time()
        try:
            return await asyncio.wait_for(answer, min(self.cfg.anpr.claude.timeout_s, left))
        except TimeoutError:
            return None

    async def _checked(
        self,
        lane: LaneConfig,
        attempt_id: uuid.UUID,
        r: PlateRead,
        claude: asyncio.Task[tuple[Plate, str] | None],
        ends: float,
    ) -> tuple[Plate, str] | None:
        """Claude's plate when it is not the local read `r`; None: the same, or no answer. Its own
        tries end first: they may look at a frame without the plate."""
        if not claude.done():
            claude.cancel()
            await asyncio.wait({claude})
        got = None if claude.cancelled() else claude.result()
        if got is None:
            check = self._pending(lane, attempt_id, self._claude_check(lane, attempt_id, r))
            got = await self._in_time(check, ends)
        same = got is not None and got[0].key == r.key
        log.info("lane %s: local read %s, claude %s", lane.id, r.plate,
                 "the same" if same else got[0].display if got else "no answer")  # fmt: skip
        return None if same else got

    async def _claude_check(
        self, lane: LaneConfig, attempt_id: uuid.UUID, r: PlateRead
    ) -> tuple[Plate, str] | None:
        assert self.fallback is not None
        try:
            view = close_up(r.frame, r.box)
            got = await self.fallback.read(view)
        except Exception as e:  # the type only, as in _claude_tries
            log.warning("claude check on lane %s failed: %s", lane.id, type(e).__name__)
            return None
        self._claude_tried(lane, attempt_id, view, got)
        return got

    async def _read_local(
        self, lane: LaneConfig, attempt_id: uuid.UUID, before: Sequence[Image] = ()
    ) -> tuple[PlateRead, bool]:
        """The read, and whether it is off a frame of `before`. Reads one frame a try, again and
        again, until a plate shows up. One frame, not anpr.vote_frames: five took longer than
        identify_s on the Celeron, so no vote ever ended; the tag check (PLATE_RFID_MISMATCH) and
        Claude's (_checked) still catch a misread. A live frame and one of `before` take turns, the
        live one first: it may contradict the tag."""
        cfg = self.cfg.anpr.model_copy(update={"vote_frames": 1})
        failed, kept, turn = False, list(before), False  # a live frame first
        while True:
            old = kept.pop(0) if kept and turn else None
            turn = not turn
            try:
                detector = within(self.detector, self.area_for(lane))
                source = self._source(lane) if old is None else Still(old)
                r, frames = None, await source.frames(1, FRAME_INTERVAL_MS)
                if frames:
                    img, heard = frames[0][0], Heard(self.ocr)
                    r = await read_plate(Still(img), detector, heard, cfg)
                    plate, text = r.plate if r else None, " | ".join(heard.texts)
                    self._tried(lane, attempt_id, img, "local", plate, text, old is not None)
            except Exception:  # a camera away: try again, logged once per pass
                if not failed:
                    log.exception("plate read failed on lane %s", lane.id)
                failed, r = True, None
            if r is not None and (old is None or self._is_tags(lane, r.key)):
                return r, old is not None
            await asyncio.sleep(RETRY_GAP_S)

    def _tried(
        self,
        lane: LaneConfig,
        attempt_id: uuid.UUID,
        img: Image,
        by: Literal["local", "claude"],
        plate: str | None,
        text: str,
        kept: bool,
    ) -> None:
        """One try told to the lane, its picture written in the background: never in the way."""
        last, n = self._tries.get(lane.id, (attempt_id, 0))
        n = n + 1 if last == attempt_id else 1
        if n > TRIES_KEPT:
            return
        self._tries[lane.id] = attempt_id, n
        tried = AnprTry(ts=self.clock.now(), attempt_id=attempt_id, n=n, by=by, plate=plate,
                        text=text[:TEXT_KEPT], kept=kept)  # fmt: skip
        self.bus.publish(lane.id, ANPR_TRY, tried)
        if folder := self.cfg.evidence.dir:
            loop = asyncio.get_running_loop()
            loop.run_in_executor(None, keep_try, Path(folder), attempt_id, n, img)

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
        and alongside them as many frames of `before`."""
        live = asyncio.Event()
        tries = self._claude_tries(lane, attempt_id, reader, live)
        kept = self._claude_before(lane, attempt_id, reader, before, live)
        return self._pending(lane, attempt_id, _first(tries, kept))

    def _pending(
        self,
        lane: LaneConfig,
        attempt_id: uuid.UUID,
        reading: Coroutine[Any, Any, tuple[Plate, str] | None],
    ) -> asyncio.Task[tuple[Plate, str] | None]:
        """Claude's reading as a task, the lane showing "pending" until it ends, answered, failed
        or cancelled."""
        self.bus.publish(lane.id, ANPR_PENDING, AnprPending(attempt_id=attempt_id, pending=True))
        task = asyncio.create_task(reading)
        task.add_done_callback(
            lambda _t: self.bus.publish(
                lane.id, ANPR_PENDING, AnprPending(attempt_id=attempt_id, pending=False)
            )
        )
        return task

    async def _claude_tries(
        self, lane: LaneConfig, attempt_id: uuid.UUID, reader: PlateFallback, tried: asyncio.Event
    ) -> tuple[Plate, str] | None:
        """`tried` is set once the first live frame was read, whatever came of it. The frames go
        whole: the detector's tallest text lines are often the truck's lettering, not its plate."""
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
            self._claude_tried(lane, attempt_id, frames[0][0], got)
            if got is not None:
                return got
        tried.set()
        return None

    def _claude_tried(
        self,
        lane: LaneConfig,
        attempt_id: uuid.UUID,
        img: Image,
        got: tuple[Plate, str] | None,
        kept: bool = False,
    ) -> None:
        plate, text = (got[0].display, got[1]) if got else (None, "")
        self._tried(lane, attempt_id, img, "claude", plate, text, kept)

    async def _claude_before(
        self,
        lane: LaneConfig,
        attempt_id: uuid.UUID,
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
            self._claude_tried(lane, attempt_id, img, got, kept=True)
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

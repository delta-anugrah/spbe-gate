"""The plate read of the gate lanes (SPEC-EDGE §5): while a pass is IDENTIFYING, the lane's ANPR
camera is read and voted over a few frames (pipeline.py), again and again until a plate shows up,
and the first plate is published on `anpr` for that pass. Each lane's camera is kept open from
startup, so the first vehicle after a restart already has frames."""

import asyncio
import contextlib
import logging
import uuid
from collections.abc import Callable
from dataclasses import dataclass

from spbe_edge.bus import Bus
from spbe_edge.clock import Clock
from spbe_edge.config import CameraConfig, LaneConfig, Settings
from spbe_edge.devices.base import FrameSource
from spbe_edge.devices.camera import CameraRegistry
from spbe_edge.topics import ANPR, STATE, AnprRead
from spbe_edge.vision.anpr.base import PlateDetector, PlateOcr
from spbe_edge.vision.anpr.pipeline import read_plate

log = logging.getLogger(__name__)
RETRY_GAP_S = 0.3  # between two reads of one pass: the OCR runs on the CPU
KEEP_OPEN_S = 5.0  # how soon a camera changed on the Kamera ANPR page is opened (RELOAD_S)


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

    async def run(self) -> None:
        """Read every lane's plate as its vehicles come, until cancelled."""
        async with asyncio.TaskGroup() as tasks:
            for lane in self.cfg.lanes:
                tasks.create_task(self._keep_open(lane))
                tasks.create_task(self._watch(lane))

    async def _keep_open(self, lane: LaneConfig) -> None:
        """The lane's camera grabbing from startup on, and its new one after a page change."""
        if self.cameras_ready is not None:  # else the config's camera would open, never closed
            await self.cameras_ready.wait()
        while True:
            self.cameras.get(self.camera_for(lane))
            await asyncio.sleep(KEEP_OPEN_S)

    async def _watch(self, lane: LaneConfig) -> None:
        seen: uuid.UUID | None = None
        reading: asyncio.Task[None] | None = None
        with self.bus.subscribe(lane.id, STATE) as states:
            try:
                async for snap in states:
                    if snap.state != "IDENTIFYING" or snap.attempt_id != seen:
                        if reading is not None:  # the pass moved on: its plate is no use now
                            reading.cancel()
                            reading = None
                    if snap.state == "IDENTIFYING" and snap.attempt_id not in (None, seen):
                        seen = snap.attempt_id
                        reading = asyncio.create_task(self._read(lane, snap.attempt_id))
            finally:
                if reading is not None:
                    reading.cancel()

    async def _read(self, lane: LaneConfig, attempt_id: uuid.UUID) -> None:
        """Reads until a plate shows up, then publishes it once. Bounded by identify_s: the lane
        decides on the tag alone by then (flagged ANPR_MISS)."""
        failed = False
        with contextlib.suppress(TimeoutError):
            async with asyncio.timeout(self.cfg.timeouts.identify_s):
                while True:
                    snap = self.snapshot_for(lane)
                    camera = snap or self.cameras.get(self.camera_for(lane))
                    try:
                        r = await read_plate(camera, self.detector, self.ocr, self.cfg.anpr)
                    except Exception:  # a camera away: try again, logged once per pass
                        if not failed:
                            log.exception("plate read failed on lane %s", lane.id)
                        failed, r = True, None
                        if snap is not None:  # no picture: the stream still reads the plate
                            stream = self.cameras.get(self.camera_for(lane))
                            with contextlib.suppress(Exception):
                                r = await read_plate(stream, self.detector, self.ocr, self.cfg.anpr)
                    if r is not None:
                        read = AnprRead(
                            ts=self.clock.now(),
                            plate=r.plate,
                            conf=r.conf,
                            raw_text=r.raw_text,
                            attempt_id=attempt_id,
                        )
                        self.bus.publish(lane.id, ANPR, read)
                        return
                    await asyncio.sleep(RETRY_GAP_S)

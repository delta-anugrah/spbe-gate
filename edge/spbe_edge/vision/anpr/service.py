"""The plate read of the gate lanes (SPEC-EDGE §5): when a vehicle comes to a lane (a new pass
enters IDENTIFYING), the lane's ANPR camera is read and voted over a few frames (pipeline.py), and
the plate published on `anpr` for that pass."""

import asyncio
import logging
import uuid
from collections.abc import Callable
from dataclasses import dataclass

from spbe_edge.bus import Bus
from spbe_edge.clock import Clock
from spbe_edge.config import CameraConfig, LaneConfig, Settings
from spbe_edge.devices.camera import CameraRegistry
from spbe_edge.topics import ANPR, STATE, AnprRead
from spbe_edge.vision.anpr.base import PlateDetector, PlateOcr
from spbe_edge.vision.anpr.pipeline import read_plate

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class AnprService:
    cfg: Settings
    detector: PlateDetector
    ocr: PlateOcr
    cameras: CameraRegistry
    bus: Bus
    clock: Clock
    camera_for: Callable[[LaneConfig], CameraConfig] = lambda lane: lane.anpr_camera

    async def run(self) -> None:
        """Read every lane's plate as its vehicles come, until cancelled."""
        async with asyncio.TaskGroup() as tasks:
            for lane in self.cfg.lanes:
                tasks.create_task(self._watch(lane))

    async def _watch(self, lane: LaneConfig) -> None:
        read_for: uuid.UUID | None = None
        with self.bus.subscribe(lane.id, STATE) as states:
            async for snap in states:
                if snap.state == "IDENTIFYING" and snap.attempt_id not in (None, read_for):
                    read_for = snap.attempt_id
                    await self._read(lane, snap.attempt_id)

    async def _read(self, lane: LaneConfig, attempt_id: uuid.UUID | None) -> None:
        camera = self.cameras.get(self.camera_for(lane))
        try:
            r = await read_plate(camera, self.detector, self.ocr, self.cfg.anpr)
        except Exception:  # a camera away: the tag still decides, flagged ANPR_MISS
            log.exception("plate read failed on lane %s", lane.id)
            return
        if r is not None:  # no plate in view: the tag decides, flagged ANPR_MISS
            read = AnprRead(
                ts=self.clock.now(),
                plate=r.plate,
                conf=r.conf,
                raw_text=r.raw_text,
                attempt_id=attempt_id,
            )
            self.bus.publish(lane.id, ANPR, read)

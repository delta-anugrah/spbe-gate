"""Evidence photos of a pass (Abel 2026-12-16): the plate camera's frame once the lane has its
plate, the crew's face camera frame once the face matched. Small JPEGs in evidence.dir, one per
pass and kind, deleted after evidence.retention_days (SPEC-DATA: frames 90 days). The face photo
is personal data (UU PDP): kept only on the PC, never sent to the cloud."""

import asyncio
import logging
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

import cv2
import numpy as np

from spbe_edge.bus import Bus
from spbe_edge.config import CameraConfig, LaneConfig, Settings
from spbe_edge.devices.base import Image
from spbe_edge.devices.camera import CameraRegistry
from spbe_edge.topics import STATE

log = logging.getLogger(__name__)

Kind = Literal["plate", "face"]
TRY_MAX_WIDTH, TRY_QUALITY = 1280, 75  # a plate read's picture: the characters stay legible
TRY_KEEP_S = 14 * 86400  # up to TRIES_KEPT a pass (vision/anpr/service.py): gone sooner
PURGE_S = 3600.0  # how often old photos are looked for


def photo_path(folder: Path, attempt_id: uuid.UUID, kind: Kind) -> Path:
    return folder / f"{attempt_id}-{kind}.jpg"


def try_path(folder: Path, attempt_id: uuid.UUID, n: int) -> Path:
    return folder / f"{attempt_id}-try{n}.jpg"


def keep_try(folder: Path, attempt_id: uuid.UUID, n: int, img: Image) -> None:
    """The picture of one plate read try; a full disk must not stop the read."""
    try:
        path = try_path(folder, attempt_id, n)
        path.write_bytes(compress(img, TRY_MAX_WIDTH, TRY_QUALITY))
    except Exception:
        log.exception("plate try photo %d of %s not kept", n, attempt_id)


def compress(img: Image, max_width: int, quality: int) -> bytes:
    """A small JPEG: shrunk to max_width, at the given quality (a 1080p frame is ~40 KB)."""
    h, w = img.shape[:2]
    if w > max_width:
        img = np.asarray(cv2.resize(img, (max_width, round(h * max_width / w))), np.uint8)
    return bytes(cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, quality])[1])


@dataclass
class EvidenceService:
    cfg: Settings
    cameras: CameraRegistry
    bus: Bus
    plate_camera: Callable[[LaneConfig], CameraConfig]
    saved: dict[tuple[uuid.UUID, Kind], None] = field(default_factory=dict)  # in order taken

    @property
    def folder(self) -> Path | None:
        d = self.cfg.evidence.dir
        return Path(d) if d else None

    async def run(self) -> None:
        """Photograph every lane's passes, and drop old photos, until cancelled. No folder set:
        nothing is kept."""
        if self.folder is None:
            return
        self.folder.mkdir(parents=True, exist_ok=True)
        async with asyncio.TaskGroup() as tasks:
            tasks.create_task(self._purge())
            for lane in self.cfg.lanes:
                tasks.create_task(self._watch(lane))

    async def _watch(self, lane: LaneConfig) -> None:
        with self.bus.subscribe(lane.id, STATE) as states:
            async for snap in states:
                if snap.attempt_id is None:
                    continue
                if snap.plate is not None:
                    await self._take(snap.attempt_id, "plate", self.plate_camera(lane))
                if snap.crew is not None and lane.face_camera is not None:
                    await self._take(snap.attempt_id, "face", lane.face_camera)

    async def _take(self, attempt_id: uuid.UUID, kind: Kind, camera: CameraConfig) -> None:
        """The camera's newest frame for this pass, once; a camera with no frame keeps none."""
        folder = self.folder
        if folder is None or (attempt_id, kind) in self.saved:
            return
        latest = self.cameras.get(camera).latest()
        if latest is None:
            return
        self.saved[(attempt_id, kind)] = None
        if len(self.saved) > 1000:  # a long-running PC: forget the oldest passes
            self.saved = dict.fromkeys(list(self.saved)[-500:])
        cfg = self.cfg.evidence
        path = photo_path(folder, attempt_id, kind)
        loop = asyncio.get_running_loop()
        try:
            jpg = await loop.run_in_executor(None, compress, latest[0], cfg.max_width, cfg.quality)
            await loop.run_in_executor(None, path.write_bytes, jpg)
        except Exception:  # a full disk must not stop the gate
            log.exception("evidence photo %s of %s not kept", kind, attempt_id)

    async def _purge(self) -> None:
        folder = self.folder
        if folder is None:
            return
        keep_s = self.cfg.evidence.retention_days * 86400
        while True:
            now = time.time()
            for photo in folder.glob("*.jpg"):
                try:
                    keep = min(keep_s, TRY_KEEP_S) if "-try" in photo.name else keep_s
                    if photo.stat().st_mtime < now - keep:
                        photo.unlink()
                except OSError:
                    pass  # gone already
            await asyncio.sleep(PURGE_S)

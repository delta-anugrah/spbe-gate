"""One gate CCTV photo per pass for the cloud (bpt `spbe.unggah_foto`, posted by agen-lokasi): a
frame of cctv.url when the barrier opens at gate-in (`masuk`) and at gate-out (`keluar`), WebP
at most 960 px wide, kept in cctv.foto_dir with a gate_photos row until agen-lokasi acks it
(serah.py).

Taken beside the pass, never in its way: the lane only starts it after its transaction committed,
and a slow, failed or unstorable grab is logged and leaves no row. The frame is read in process
(OpenCV's FFmpeg), not by an ffmpeg command: the url carries the camera's password, which a
command line would show to every user of the PC (`ps`)."""

import asyncio
import hashlib
import logging
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from spbe_edge.config import CctvConfig
from spbe_edge.db.models import GatePhoto
from spbe_edge.ids import uuid7

log = logging.getLogger(__name__)

WIDTH = 960
QUALITY = 70  # about 50 KB at 960 px; the cloud refuses over 200 KB


def encode(img: Any) -> bytes:
    """The frame as WebP, shrunk to WIDTH when wider; a smaller frame keeps its size."""
    h, w = img.shape[:2]
    if w > WIDTH:
        img = np.asarray(cv2.resize(img, (WIDTH, max(2, round(h * WIDTH / w)))), np.uint8)
    return bytes(cv2.imencode(".webp", img, [cv2.IMWRITE_WEBP_QUALITY, QUALITY])[1])


def _grab(url: str, timeout_ms: int) -> bytes | None:
    """One frame of the camera, encoded; None when it gives none."""
    params = [cv2.CAP_PROP_OPEN_TIMEOUT_MSEC, timeout_ms]
    params += [cv2.CAP_PROP_READ_TIMEOUT_MSEC, timeout_ms]
    cap = cv2.VideoCapture(url, cv2.CAP_FFMPEG, params)  # FFmpeg only: others print the url
    try:
        ok, frame = cap.read() if cap.isOpened() else (False, None)
    finally:
        cap.release()
    return encode(frame) if ok and frame is not None else None


async def ambil_foto(url: str, timeout_s: float) -> bytes | None:
    """The camera's frame as WebP within timeout_s, else None; failures logged, never the url."""
    grab = asyncio.to_thread(_grab, url, int(timeout_s * 1000))
    try:
        # on a timeout the thread ends by itself on OpenCV's own open/read timeouts
        webp = await asyncio.wait_for(grab, timeout_s)
    except TimeoutError:
        log.warning("gate photo: no frame from the CCTV within %.1f s", timeout_s)
        return None
    except Exception as e:
        log.warning("gate photo: the CCTV failed (%s)", type(e).__name__)
        return None
    if webp is None:
        log.warning("gate photo: the CCTV gave no frame")
    return webp


def _tulis(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


@dataclass
class FotoGate:
    cfg: CctvConfig
    sessions: async_sessionmaker[AsyncSession]
    tasks: set[asyncio.Task[None]] = field(default_factory=set)

    def ambil(self, visit_id: uuid.UUID, jenis: str) -> None:
        """Take the pass's photo in the background; off without a url or a folder."""
        if not self.cfg.url or not self.cfg.foto_dir:
            return
        try:
            task = asyncio.create_task(self.simpan(visit_id, jenis))
        except Exception:  # the pass is committed already: a photo never fails it
            log.exception("gate photo of visit %s not started", visit_id)
            return
        self.tasks.add(task)
        task.add_done_callback(self.tasks.discard)

    async def simpan(self, visit_id: uuid.UUID, jenis: str) -> None:
        webp = await ambil_foto(self.cfg.url, self.cfg.timeout_s)
        if webp is None or not self.cfg.foto_dir:
            return
        photo_id = uuid7()
        path = Path(self.cfg.foto_dir) / f"{photo_id}.webp"
        try:
            await asyncio.to_thread(_tulis, path, webp)
            async with self.sessions() as s, s.begin():
                s.add(
                    GatePhoto(
                        photo_id=photo_id,
                        visit_id=visit_id,
                        jenis=jenis,
                        sha256=hashlib.sha256(webp).hexdigest(),
                        path=str(path),
                        size=len(webp),
                    )
                )
        except Exception:  # a full disk or the DB away: no photo, the gate goes on
            log.exception("gate photo %s of visit %s not kept", jenis, visit_id)
            path.unlink(missing_ok=True)

    async def stop(self) -> None:
        for task in self.tasks:
            task.cancel()
        await asyncio.gather(*self.tasks, return_exceptions=True)
        self.tasks.clear()

"""GET /recording: the recording (spbe_edge/recording.py) for the tablet's Rekaman tab,
each plate camera's switch and newest file, and the folder's size against its limits.

Not under /anpr/, which the plate pages read: recordings show drivers' faces."""

import asyncio
import shutil
import time
from datetime import UTC, datetime
from pathlib import Path

from fastapi import APIRouter
from sqlalchemy import select

from spbe_edge.api.deps import Svc
from spbe_edge.db.models import AnprCamera, Lane

router = APIRouter()
ACTIVE_S = 90.0  # ffmpeg writes its file all the time: an older newest file means it stopped


def _files(folder: Path) -> list[tuple[str, str, float, int]]:
    """camera code, file name, mtime, size of every recording; a file gone meanwhile left out."""
    out = []
    for f in folder.glob("*/*.mp4"):
        try:
            st = f.stat()
        except OSError:
            continue
        out.append((f.parent.name, f.name, st.st_mtime, st.st_size))
    return out


def _writing(folder: Path) -> dict[str, float]:
    """camera code -> newest mtime of the pieces mode gerakan is still judging (<code>/tmp/)."""
    out: dict[str, float] = {}
    for f in folder.glob("*/tmp/*.mp4"):
        try:
            mtime = f.stat().st_mtime
        except OSError:
            continue
        code = f.parent.parent.name
        out[code] = max(out.get(code, 0.0), mtime)
    return out


def _scan(folder: Path) -> tuple[list[tuple[str, str, float, int]], dict[str, float], int | None]:
    try:
        return _files(folder), _writing(folder), shutil.disk_usage(folder).free
    except OSError:  # no folder yet, or removed during the scan
        return [], {}, None


@router.get("/recording")
async def recording_status(svc: Svc) -> dict[str, object]:
    cfg = svc.cfg.recording
    async with svc.sessions() as s:
        rows = (
            await s.execute(
                select(AnprCamera, Lane.code)
                .join(Lane, Lane.id == AnprCamera.lane_id)
                .where(AnprCamera.deleted_at.is_(None))
                .order_by(AnprCamera.code)
            )
        ).all()
    files, writing, free = (
        await asyncio.to_thread(_scan, Path(cfg.dir)) if cfg.dir else ([], {}, None)
    )
    now = time.time()
    cameras = []
    for cam, lane in rows:
        own = [f for f in files if f[0] == cam.code]
        newest = max(own, key=lambda f: f[2], default=None)
        cameras.append(
            {
                "id": str(cam.id),
                "code": cam.code,
                "name": cam.name,
                "lane": lane,
                "enabled": cam.enabled,
                "recording": cam.recording,
                "active": now - max(newest[2] if newest else 0.0, writing.get(cam.code, 0.0))
                <= ACTIVE_S,
                "newest": None
                if newest is None
                else {
                    "file": newest[1],
                    "at": datetime.fromtimestamp(newest[2], UTC).isoformat().replace("+00:00", "Z"),
                    "bytes": newest[3],
                },
                "bytes": sum(f[3] for f in own),
            }
        )
    return {
        "configured": bool(cfg.dir),
        "mode": cfg.mode,
        "piece_s": cfg.segment_s if cfg.mode == "terus" else cfg.clip_s,
        "max_gb": cfg.max_gb,
        "min_free_gb": cfg.min_free_gb,
        "total_bytes": sum(f[3] for f in files),
        "free_bytes": free,
        "cameras": cameras,
    }

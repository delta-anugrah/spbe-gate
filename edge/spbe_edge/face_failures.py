"""A picture of every face scan that failed, for our own team to see why (Abel 2026-12-30): a
registration, a gate check or the Face ID test. Small JPEGs in evidence.dir/face-failures, named by
time, scan and reason codes, never by crew. Personal data (UU PDP, CLAUDE.md hard rule 2): only on
the PC, never logged or sent to the cloud, shown to a Developer alone, deleted after KEEP_S."""

import asyncio
import logging
import re
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

from spbe_edge.config import EvidenceConfig
from spbe_edge.devices.base import Image
from spbe_edge.evidence import PURGE_S, compress

log = logging.getLogger(__name__)

Scan = Literal["register", "gate", "test"]
KEEP_S = 7 * 86400
MAX_KEPT = 1000  # ~30 KB each: a camera failing all week cannot fill the disk
NAME = re.compile(r"(\d{13})-(register|gate|test)-([A-Z_]+?)(?:-([A-Z_]+))?")


class FaceFailure(BaseModel):
    id: str  # the file's name without .jpg
    ts: datetime
    scan: Scan
    reason: str
    hint: str | None  # why most frames did not count


def folder_of(cfg: EvidenceConfig) -> Path | None:
    return Path(cfg.dir) / "face-failures" if cfg.dir else None


async def keep_failure(
    cfg: EvidenceConfig, scan: Scan, reason: str, img: Image | None, hint: str | None = None
) -> None:
    """Keep the picture of a failed scan, if there is one; a full disk must not stop the scan."""
    folder = folder_of(cfg)
    if folder is None or img is None:
        return
    parts = [str(time.time_ns() // 1_000_000), scan, reason, *([hint] if hint else [])]
    path = folder / f"{'-'.join(parts)}.jpg"

    def write() -> None:
        folder.mkdir(parents=True, exist_ok=True)
        path.write_bytes(compress(img, cfg.max_width, cfg.quality))

    try:
        await asyncio.get_running_loop().run_in_executor(None, write)
    except Exception:
        log.exception("photo of a failed face scan not kept")


def failures(cfg: EvidenceConfig) -> list[FaceFailure]:
    """The pictures kept, newest first."""
    folder, found = folder_of(cfg), []
    for photo in folder.glob("*.jpg") if folder else ():
        if m := NAME.fullmatch(photo.stem):
            ts = datetime.fromtimestamp(int(m[1]) / 1000, UTC)
            found.append(
                FaceFailure.model_validate(
                    {"id": photo.stem, "ts": ts, "scan": m[2], "reason": m[3], "hint": m[4]}
                )
            )
    return sorted(found, key=lambda f: f.id, reverse=True)


def failure_path(cfg: EvidenceConfig, name: str) -> Path | None:
    """The picture of failures()'s `id`; None for any other name, a path among them."""
    folder = folder_of(cfg)
    return folder / f"{name}.jpg" if folder and NAME.fullmatch(name) else None


async def sweep(cfg: EvidenceConfig) -> None:
    """purge() every hour, until cancelled."""
    if (folder := folder_of(cfg)) is None:
        return
    while True:
        try:
            await asyncio.get_running_loop().run_in_executor(None, purge, folder)
        except OSError:
            log.exception("old photos of failed face scans not deleted")
        await asyncio.sleep(PURGE_S)


def purge(folder: Path) -> None:
    """Drop the pictures past KEEP_S, and the oldest beyond MAX_KEPT."""
    oldest = (time.time() - KEEP_S) * 1000
    photos = sorted(folder.glob("*.jpg"), reverse=True)  # by name: the newest first
    for i, photo in enumerate(photos):
        m = NAME.fullmatch(photo.stem)
        if i >= MAX_KEPT or m is None or int(m[1]) < oldest:
            photo.unlink(missing_ok=True)

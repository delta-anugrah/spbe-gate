"""MJPEG live preview (multipart/x-mixed-replace), shared by the face and the plate pages."""

import asyncio
from collections.abc import AsyncIterator, Callable
from typing import TypeVar

import cv2
import numpy as np

from spbe_edge.config import PreviewConfig
from spbe_edge.devices.base import FrameSource, Image

MEDIA_TYPE = "multipart/x-mixed-replace; boundary=frame"
PREVIEW = PreviewConfig()  # the config's defaults
T = TypeVar("T")


async def mjpeg(
    source: FrameSource,
    analyze: Callable[[Image], T],
    draw: Callable[[Image, T], Image],
    preview: PreviewConfig = PREVIEW,
    fps: float | None = None,
) -> AsyncIterator[bytes]:
    """Every frame at `fps` (preview.fps when None) with the latest analysis drawn on it, shrunk and
    compressed as `preview` says. The analysis (face or plate detection, 0.1-0.7 s a frame) runs in
    the background on the newest frame, one at a time: a slow detector makes the boxes trail a
    little instead of making the video stutter."""
    loop = asyncio.get_running_loop()
    job: asyncio.Future[T] | None = None
    found: T | None = None
    analysed = None  # timestamp of the frame last analysed: a paused video is analysed once
    gap = 1 / (fps or preview.fps)
    while True:
        if (latest := source.latest()) is not None:
            img, ts = latest
            if job is not None and job.done():
                found, job = job.result(), None
            if job is None and ts != analysed:
                job, analysed = loop.run_in_executor(None, analyze, img), ts
            jpg = await loop.run_in_executor(None, _encode, img, draw, found, preview)
            yield part(jpg)
        await asyncio.sleep(gap)


def part(jpg: bytes) -> bytes:
    """One frame of the stream; its Content-Length lets the web app (lib/mjpeg.ts) cut it out."""
    head = f"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: {len(jpg)}\r\n\r\n"
    return head.encode() + jpg + b"\r\n"


def _encode(
    img: Image, draw: Callable[[Image, T], Image], found: T | None, preview: PreviewConfig
) -> bytes:
    return jpeg(img if found is None else draw(img, found), preview.max_width, preview.quality)


def jpeg(img: Image, max_width: int = 960, quality: int = 80) -> bytes:
    """JPEG for the tablet; big frames are shrunk first (a 1080p camera is 4x the bytes)."""
    h, w = img.shape[:2]
    if w > max_width:
        img = np.asarray(cv2.resize(img, (max_width, round(h * max_width / w))), np.uint8)
    return bytes(cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, quality])[1])

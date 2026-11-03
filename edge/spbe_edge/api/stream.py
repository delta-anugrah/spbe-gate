"""MJPEG live preview (multipart/x-mixed-replace), shared by the face and the plate pages."""

import asyncio
from collections.abc import AsyncIterator, Callable
from typing import TypeVar

import cv2
import numpy as np

from spbe_edge.devices.base import FrameSource, Image

MEDIA_TYPE = "multipart/x-mixed-replace; boundary=frame"
FPS = 15.0
T = TypeVar("T")


async def mjpeg(
    source: FrameSource,
    analyze: Callable[[Image], T],
    draw: Callable[[Image, T], Image],
    fps: float = FPS,
) -> AsyncIterator[bytes]:
    """Every frame at `fps` with the latest analysis drawn on it. The analysis (face or plate
    detection, 0.1-0.7 s a frame) runs in the background on the newest frame, one at a time: a
    slow detector makes the boxes trail a little instead of making the video stutter."""
    loop = asyncio.get_running_loop()
    job: asyncio.Future[T] | None = None
    found: T | None = None
    analysed = None  # timestamp of the frame last analysed: a paused video is analysed once
    while True:
        if (latest := source.latest()) is not None:
            img, ts = latest
            if job is not None and job.done():
                found, job = job.result(), None
            if job is None and ts != analysed:
                job, analysed = loop.run_in_executor(None, analyze, img), ts
            jpg = await loop.run_in_executor(None, _encode, img, draw, found)
            yield b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + jpg + b"\r\n"
        await asyncio.sleep(1 / fps)


def _encode(img: Image, draw: Callable[[Image, T], Image], found: T | None) -> bytes:
    return jpeg(img if found is None else draw(img, found))


def jpeg(img: Image, max_width: int = 960) -> bytes:
    """JPEG for the tablet; big frames are shrunk first (a 1080p camera is 4x the bytes)."""
    h, w = img.shape[:2]
    if w > max_width:
        img = np.asarray(cv2.resize(img, (max_width, round(h * max_width / w))), np.uint8)
    return bytes(cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 80])[1])

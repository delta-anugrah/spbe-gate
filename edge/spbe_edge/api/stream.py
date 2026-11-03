"""MJPEG live preview (multipart/x-mixed-replace), shared by the face and the plate pages."""

import asyncio
from collections.abc import AsyncIterator, Callable

import cv2
import numpy as np

from spbe_edge.devices.base import FrameSource, Image

MEDIA_TYPE = "multipart/x-mixed-replace; boundary=frame"


async def mjpeg(
    source: FrameSource, render: Callable[[Image], bytes], fps: float
) -> AsyncIterator[bytes]:
    loop = asyncio.get_running_loop()
    while True:
        if (latest := source.latest()) is not None:
            jpg = await loop.run_in_executor(None, render, latest[0])
            yield b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + jpg + b"\r\n"
        await asyncio.sleep(1 / fps)


def jpeg(img: Image, max_width: int = 960) -> bytes:
    """JPEG for the tablet; big frames are shrunk first (a 1080p camera is 4x the bytes)."""
    h, w = img.shape[:2]
    if w > max_width:
        img = np.asarray(cv2.resize(img, (max_width, round(h * max_width / w))), np.uint8)
    return bytes(cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 80])[1])

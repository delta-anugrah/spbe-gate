"""MJPEG preview: the video keeps its frame rate while the slow detector runs in the background."""

import time

import cv2
import numpy as np
from helpers import ListSource

from spbe_edge.api import stream
from spbe_edge.config import PreviewConfig
from spbe_edge.devices.base import Image


def brightness(part: bytes) -> float:
    img = cv2.imdecode(np.frombuffer(part.split(b"\r\n\r\n", 1)[1], np.uint8), cv2.IMREAD_GRAYSCALE)
    assert img is not None, "part is not a JPEG"
    return float(img.mean())


async def test_a_frame_that_did_not_change_is_analysed_once() -> None:  # e.g. a paused video
    analysed: list[Image] = []

    def detect(img: Image) -> str:
        analysed.append(img)
        return "plate box"

    still = ListSource([np.zeros((48, 64, 3), np.uint8)])  # one frame, one timestamp
    parts = 0
    async for _ in stream.mjpeg(still, detect, lambda img, _found: img, fps=100):
        parts += 1
        if parts == 20:
            break

    assert len(analysed) == 1


async def test_video_keeps_its_frame_rate_while_a_slow_detector_runs() -> None:
    detections: list[Image] = []

    def detect(img: Image) -> str:  # 0.3 s, like PP-OCR on a 720x1280 frame
        detections.append(img)
        time.sleep(0.3)
        return "plate box"

    def draw(img: Image, found: str) -> Image:
        return np.full_like(img, 255)

    parts: list[bytes] = []
    start = time.monotonic()
    async for part in stream.mjpeg(
        ListSource([np.zeros((48, 64, 3), np.uint8)]), detect, draw, fps=50
    ):
        parts.append(part)
        if time.monotonic() - start > 0.6:
            break

    assert len(parts) >= 10  # one frame per detection before: 2 in 0.6 s
    assert len(detections) <= 3  # one detection at a time
    assert brightness(parts[0]) < 50 < 200 < brightness(parts[-1])  # boxes show once found


async def test_preview_frames_are_shrunk_and_compressed_as_configured() -> None:
    rng = np.random.default_rng(0)
    big = np.asarray(rng.integers(0, 255, (720, 1280, 3)), np.uint8)  # a busy 720p frame

    async def first(preview: PreviewConfig) -> bytes:
        frames = stream.mjpeg(ListSource([big]), lambda _img: None, lambda img, _n: img, preview)
        return (await anext(frames)).split(b"\r\n\r\n", 1)[1]

    sharp = await first(PreviewConfig())  # the default: 1280 px q85, the frame's own width
    small = await first(PreviewConfig(max_width=640, quality=70))  # the default before 2026-12-21
    img = cv2.imdecode(np.frombuffer(small, np.uint8), cv2.IMREAD_COLOR)
    whole = cv2.imdecode(np.frombuffer(sharp, np.uint8), cv2.IMREAD_COLOR)

    assert img is not None and img.shape[1] == 640
    assert whole is not None and whole.shape[1] == 1280
    assert len(small) < len(sharp) / 2


async def test_each_part_says_its_jpegs_length() -> None:  # the web app cuts frames by it
    black = ListSource([np.zeros((48, 64, 3), np.uint8)])
    frames = stream.mjpeg(black, lambda _i: None, lambda i, _n: i)
    head, rest = (await anext(frames)).split(b"\r\n\r\n", 1)

    size = int(head.split(b"Content-Length: ")[1])
    assert rest[:size].startswith(b"\xff\xd8") and rest[size:] == b"\r\n"

"""Plate demo with the laptop camera (M6): live text boxes and reading, multi-frame vote on demand.

    uv run --project edge python tools/anpr/demo.py [--camera 0]

Hold a plate (or a photo of one on a phone) in front of the camera. SPASI = baca plat (vote over
anpr.vote_frames frames), ESC = keluar. Until a YOLOX plate model is trained, the PaddleOCR text
detector finds text lines and the tallest plate-shaped line counts.
The edge pins opencv-python-headless: its macOS wheel still opens windows; on Linux or Windows add
`--with opencv-python==5.0.0.93` to the uv run line.
"""

import argparse
import asyncio
import sys
import time
from pathlib import Path

import cv2
from spbe_edge.config import AnprConfig, load_config
from spbe_edge.devices.camera import CaptureSource
from spbe_edge.vision.anpr.base import PlateDetector, PlateOcr
from spbe_edge.vision.anpr.engine import load_anpr
from spbe_edge.vision.anpr.fakes import FakeDetector
from spbe_edge.vision.anpr.pipeline import PlateRead, read_frame, read_plate

EDGE = Path(__file__).resolve().parents[2] / "edge"
WINDOW = "SPBE Gate - Plat"
ESC, SPACE = 27, 32
WHITE, ORANGE, GREEN, YELLOW = (255, 255, 255), (0, 140, 255), (0, 200, 0), (0, 255, 255)


def result_text(r: PlateRead | None, cfg: AnprConfig) -> str:
    if r is None:
        return "tidak terbaca - SPASI untuk coba lagi"
    return f"PLAT {r.plate}  ({r.votes}/{cfg.vote_frames} suara, conf {r.conf:.2f})"


async def run(cam: CaptureSource, detector: PlateDetector, ocr: PlateOcr, cfg: AnprConfig) -> None:
    status: str = "SPASI = baca plat, ESC = keluar"
    task: asyncio.Task[PlateRead | None] | None = None
    while True:
        await asyncio.sleep(0.01)
        if (latest := cam.latest()) is None:
            continue
        frame, view = latest[0], latest[0].copy()
        t0 = time.perf_counter()
        boxes = detector.detect(frame)
        reading = read_frame(frame, FakeDetector(boxes), ocr, cfg)  # reuse this frame's boxes
        ms = (time.perf_counter() - t0) * 1000
        for box in boxes:
            x, y, w, h = box.bbox
            cv2.rectangle(view, (x, y), (x + w, y + h), ORANGE, 1)
        if reading is not None:
            label = f"{reading.plate.display} ({reading.conf:.2f})"
            cv2.putText(view, label, (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.8, GREEN, 2)
        cv2.putText(
            view, f"{ms:.0f} ms", (view.shape[1] - 90, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.6, WHITE, 1
        )
        if task is not None and task.done():
            status, task = result_text(task.result(), cfg), None
        cv2.putText(
            view, status, (10, view.shape[0] - 12), cv2.FONT_HERSHEY_SIMPLEX, 0.6, YELLOW, 2
        )
        cv2.imshow(WINDOW, view)
        key = cv2.waitKey(1) & 0xFF
        if key == ESC:
            return
        if key == SPACE and task is None:
            status = "membaca..."
            task = asyncio.create_task(read_plate(cam, detector, ocr, cfg))


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--camera", type=int, default=0, help="index webcam (default 0)")
    args = parser.parse_args()
    cfg = load_config(EDGE / "config.example.yaml").anpr
    detector, ocr = load_anpr(cfg, EDGE)
    cam = CaptureSource(args.camera)
    cam.start()
    try:
        asyncio.run(run(cam, detector, ocr, cfg))
    finally:
        cam.stop()
        cv2.destroyAllWindows()
    return 0


if __name__ == "__main__":
    sys.exit(main())

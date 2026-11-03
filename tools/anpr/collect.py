"""Collect plate crops for labeling (M6), from a webcam, an RTSP stream or a folder of images.

    uv run --project edge python tools/anpr/collect.py SOURCE [--out .devdata/anpr] [--every 1.0]

SOURCE: webcam index ("0"), rtsp://..., or a folder. Every --every seconds the detector's boxes are
cropped to OUT/crops/*.jpg and listed in OUT/labels.csv (file, ocr_text, plate, conf). Correct the
text column by hand, then train per TRAINING.md. Full frames can show faces (PDP), so they are only
kept with --frames, for training the plate detector.
"""

import argparse
import csv
import sys
import time
from collections.abc import Iterator
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np
from spbe_edge.config import load_config
from spbe_edge.devices.base import Image
from spbe_edge.devices.camera import CaptureSource
from spbe_edge.devices.file_source import SUFFIXES
from spbe_edge.vision.anpr.engine import load_anpr
from spbe_edge.vision.anpr.plate_rules import normalize

ROOT = Path(__file__).resolve().parents[2]


def frames(source: str, every: float) -> Iterator[Image]:
    folder = Path(source)
    if folder.is_dir():
        for path in sorted(p for p in folder.iterdir() if p.suffix.lower() in SUFFIXES):
            if (img := cv2.imread(str(path))) is not None:
                yield np.asarray(img, np.uint8)
        return
    cam = CaptureSource(int(source) if source.isdigit() else source)
    cam.start()
    try:
        while True:
            time.sleep(every)
            if (latest := cam.latest()) is not None:
                yield latest[0]
    finally:
        cam.stop()


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("source")
    parser.add_argument("--out", type=Path, default=ROOT / ".devdata" / "anpr")
    parser.add_argument("--every", type=float, default=1.0, help="seconds between camera samples")
    parser.add_argument("--max", type=int, default=500, help="stop after this many crops")
    parser.add_argument(
        "--frames", action="store_true", help="also keep full frames (may show faces)"
    )
    args = parser.parse_args()

    cfg = load_config(ROOT / "edge" / "config.example.yaml").anpr
    detector, ocr = load_anpr(cfg, ROOT / "edge")
    (args.out / "crops").mkdir(parents=True, exist_ok=True)
    if args.frames:
        (args.out / "frames").mkdir(exist_ok=True)
    labels = args.out / "labels.csv"
    new_file = not labels.exists()
    saved = 0
    with labels.open("a", newline="", encoding="utf-8") as f:
        out = csv.writer(f)
        if new_file:
            out.writerow(["file", "ocr_text", "plate", "conf"])
        try:
            for frame in frames(args.source, args.every):
                stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
                if args.frames:
                    cv2.imwrite(str(args.out / "frames" / f"{stamp}.jpg"), frame)
                for i, box in enumerate(detector.detect(frame)):
                    x, y, w, h = box.bbox
                    crop = frame[max(y, 0) : y + h, max(x, 0) : x + w]
                    if crop.size == 0:
                        continue
                    text, conf = ocr.read(crop)
                    plate = normalize(text)
                    name = f"crops/{stamp}_{i}.jpg"
                    cv2.imwrite(str(args.out / name), crop)
                    out.writerow([name, text, plate.display if plate else "", f"{conf:.3f}"])
                    saved += 1
                print(f"\r{saved} crops", end="", flush=True)
                if saved >= args.max:
                    break
        except KeyboardInterrupt:
            pass
    print(f"\n{saved} crops -> {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

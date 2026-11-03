"""Face benchmark (SPEC-EDGE §6.5): FAR/FRR per threshold, ROC curve, latency per stage.

    uv run --project edge --extra benchmark python tools/benchmark/face_bench.py DIR --roc roc.png

DIR/{crew_id}/*.jpg, plus DIR/_impostor/*.jpg for faces that must never match anyone.
Tune face.match_threshold from the table; the latency lines are this machine's CPU.
"""

import argparse
import itertools
import statistics
import sys
import time
from collections.abc import Callable
from pathlib import Path

import cv2
import numpy as np
from spbe_edge.vision.face.base import FaceEmbedder, largest
from spbe_edge.vision.face.engine import MINIFASNET, SFACE, YUNET
from spbe_edge.vision.face.minifasnet import MiniFasNet
from spbe_edge.vision.face.sface import SFace
from spbe_edge.vision.face.yunet import YuNet

MODELS = Path(__file__).resolve().parents[2] / "edge" / "models"
# Pluggable: add e.g. "arcface_onnx" here once a model *with a commercial licence* is available.
EMBEDDERS: dict[str, Callable[[Path], FaceEmbedder]] = {"sface": lambda m: SFace(m / SFACE)}


def rates(genuine: list[float], impostor: list[float], th: float) -> tuple[float, float]:
    far = sum(s >= th for s in impostor) / max(len(impostor), 1)
    frr = sum(s < th for s in genuine) / max(len(genuine), 1)
    return far, frr


def ms(values: list[float]) -> str:
    return f"median {statistics.median(values):6.1f} ms  max {max(values):6.1f} ms"


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("dataset", type=Path)
    parser.add_argument("--embedder", choices=sorted(EMBEDDERS), default="sface")
    parser.add_argument("--roc", type=Path, help="write the ROC curve to this PNG")
    args = parser.parse_args()

    detector, embedder = YuNet(MODELS / YUNET), EMBEDDERS[args.embedder](MODELS)
    liveness = MiniFasNet(MODELS / MINIFASNET) if (MODELS / MINIFASNET).exists() else None
    samples: list[tuple[str, np.ndarray]] = []
    timing: dict[str, list[float]] = {"detect": [], "liveness": [], "embed": []}
    for path in sorted(args.dataset.glob("*/*.jpg")):
        img = np.asarray(cv2.imread(str(path)), np.uint8)
        t0 = time.perf_counter()
        face = largest(detector.detect(img))
        t1 = time.perf_counter()
        if face is None:
            print(f"skip (no face): {path}")
            continue
        if liveness is not None:
            liveness.score(img, face)
        t2 = time.perf_counter()
        samples.append((path.parent.name, embedder.embed(img, face)))
        t3 = time.perf_counter()
        for stage, dt in (("detect", t1 - t0), ("liveness", t2 - t1), ("embed", t3 - t2)):
            timing[stage].append(dt * 1000)

    genuine, impostor = [], []
    for (ida, a), (idb, b) in itertools.combinations(samples, 2):
        same = ida == idb and ida != "_impostor"
        (genuine if same else impostor).append(float(a @ b))
    pairs = f"{len(genuine)} genuine / {len(impostor)} impostor pairs"
    print(f"{args.embedder}: {len(samples)} faces, {pairs}")
    print(" threshold    FAR     FRR")
    for th in np.arange(0.20, 0.61, 0.05):
        far, frr = rates(genuine, impostor, float(th))
        print(f"   {th:.2f}    {far:6.1%}  {frr:6.1%}")
    for stage, values in timing.items():
        if stage != "liveness" or liveness is not None:
            print(f"{stage:>9}: {ms(values[1:] or values)}")  # first call is model warm-up

    if args.roc:
        import matplotlib.pyplot as plt  # [benchmark] extra

        ths = np.linspace(-0.2, 1.0, 241)
        points = [rates(genuine, impostor, float(t)) for t in ths]
        plt.plot([far for far, _ in points], [1 - frr for _, frr in points], label=args.embedder)
        plt.xlabel("FAR")
        plt.ylabel("TAR (1 - FRR)")
        plt.title("Face verification ROC")
        plt.legend()
        plt.savefig(args.roc, dpi=120)
        print(f"ROC -> {args.roc}")


if __name__ == "__main__":
    sys.exit(main())

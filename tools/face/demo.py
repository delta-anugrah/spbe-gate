"""Face demo with the laptop camera (M5): enroll a person, then verify live.

    uv run --project edge python tools/face/demo.py enroll "Budi Santoso"
    uv run --project edge python tools/face/demo.py verify

enroll: SPASI = ambil foto (5x, hanya saat kotak hijau), ESC = batal.
verify: V = verifikasi (timeouts.face_s dari config), ESC = keluar.
Templates are kept encrypted in .devdata/face_demo.json (key: FACE_TEMPLATE_KEY, else a dev key in
.devdata/face_demo.key). No photo is written to disk; nothing about faces is logged.
The edge pins opencv-python-headless: its macOS wheel still opens windows; on Linux or Windows add
`--with opencv-python==5.0.0.93` to the uv run line.
"""

import argparse
import asyncio
import base64
import json
import os
import sys
import time
import uuid
from pathlib import Path

import cv2
import numpy as np
from spbe_edge.config import FaceConfig, load_config
from spbe_edge.devices.base import Image
from spbe_edge.devices.camera import CaptureSource
from spbe_edge.vision.face.base import Embedding, FaceEngine
from spbe_edge.vision.face.crypto import decrypt_template, encrypt_template, load_face_key
from spbe_edge.vision.face.engine import load_face_engine
from spbe_edge.vision.face.enroll import EnrollError, enroll
from spbe_edge.vision.face.verifier import Candidates, FrameAnalysis, analyze_frame, verify

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / ".devdata"
STORE, KEYFILE = DATA / "face_demo.json", DATA / "face_demo.key"
WINDOW = "SPBE Gate - Face"
ESC, SPACE = 27, 32


def face_key() -> bytes:
    if os.environ.get("FACE_TEMPLATE_KEY"):
        return load_face_key()
    DATA.mkdir(exist_ok=True)
    if not KEYFILE.exists():  # demo only; production always takes the key from the environment
        KEYFILE.write_bytes(base64.b64encode(os.urandom(32)))
    return base64.b64decode(KEYFILE.read_bytes())


def crew_uuid(name: str) -> uuid.UUID:
    return uuid.uuid5(uuid.NAMESPACE_URL, f"spbe-face-demo:{name}")


def load_store() -> dict[str, dict[str, object]]:
    return json.loads(STORE.read_text(encoding="utf-8")) if STORE.exists() else {}


def candidates(engine: FaceEngine, key: bytes) -> Candidates:
    out: dict[str, list[Embedding]] = {}
    for name, entry in load_store().items():
        if entry["model"] != engine.embedder.name:
            continue  # enrolled with another model: needs re-enrollment
        blobs = [base64.b64decode(str(b)) for b in entry["templates"]]  # type: ignore[attr-defined]
        out[name] = [
            np.frombuffer(decrypt_template(b, key, crew_uuid(name)), np.float32) for b in blobs
        ]
    return out


def draw(frame: Image, a: FrameAnalysis, cfg: FaceConfig, status: str) -> Image:
    view = frame.copy()
    if a.face is not None:
        x, y, w, h = a.face.bbox
        ok = a.valid and a.live >= cfg.live_threshold
        cv2.rectangle(view, (x, y), (x + w, y + h), (0, 200, 0) if ok else (0, 140, 255), 2)
        if not a.valid:
            label = a.quality.reason if a.quality else "?"
        else:
            who = a.crew_id if a.score >= cfg.match_threshold else "tidak dikenal"
            label = f"live {a.live:.2f} | {who} {a.score:.2f}"
        cv2.putText(
            view, label, (x, max(y - 8, 16)), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2
        )
    cv2.putText(
        view, status, (10, view.shape[0] - 12), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 255), 2
    )
    return view


async def next_frame(cam: CaptureSource) -> Image | None:
    await asyncio.sleep(0.01)
    latest = cam.latest()
    return None if latest is None else latest[0]


async def run_enroll(name: str, cam: CaptureSource, engine: FaceEngine, cfg: FaceConfig) -> int:
    photos: list[Image] = []
    while len(photos) < 5:
        if (frame := await next_frame(cam)) is None:
            continue
        a = analyze_frame(frame, {}, cfg, engine)
        cv2.imshow(
            WINDOW, draw(frame, a, cfg, f"SPASI = ambil foto {len(photos) + 1}/5, ESC = batal")
        )
        key = cv2.waitKey(1) & 0xFF
        if key == ESC:
            return 1
        if key == SPACE and a.valid and a.live >= cfg.live_threshold:
            photos.append(frame.copy())
    try:
        templates = enroll(photos, engine, cfg)
    except EnrollError as e:
        print(f"Enroll gagal: foto {e.photo}: {e.reason}. Coba lagi.")
        return 1
    key = face_key()
    store = load_store()
    store[name] = {
        "model": engine.embedder.name,
        "templates": [
            base64.b64encode(encrypt_template(t.embedding.tobytes(), key, crew_uuid(name))).decode()
            for t in templates
        ],
    }
    DATA.mkdir(exist_ok=True)
    STORE.write_text(json.dumps(store, indent=1), encoding="utf-8")
    print(f"{name}: {len(templates)} template terenkripsi tersimpan di {STORE}")
    return 0


async def run_verify(cam: CaptureSource, engine: FaceEngine, cfg: FaceConfig, face_s: float) -> int:
    cands = candidates(engine, face_key())
    if not cands:
        print('Belum ada yang di-enroll. Jalankan dulu: demo.py enroll "Nama"')
        return 1
    status, task = f"V = verifikasi ({len(cands)} orang terdaftar), ESC = keluar", None
    while True:
        if (frame := await next_frame(cam)) is None:
            continue
        if task is not None and task.done():
            r = task.result()
            scores = f"skor {r.score:.2f} live {r.live_score:.2f} ({r.frames_used} frame)"
            status = f"{r.reason} {r.crew_id or ''} {scores}"
            task = None
        cv2.imshow(WINDOW, draw(frame, analyze_frame(frame, cands, cfg, engine), cfg, status))
        key = cv2.waitKey(1) & 0xFF
        if key == ESC:
            return 0
        if key in (ord("v"), ord("V")) and task is None:
            status = "memverifikasi..."
            task = asyncio.create_task(verify(cam, cands, cfg, time.monotonic() + face_s, engine))


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("mode", choices=["enroll", "verify"])
    parser.add_argument("name", nargs="?", help="nama orang (enroll)")
    parser.add_argument("--camera", type=int, default=0, help="index webcam (default 0)")
    args = parser.parse_args()
    if args.mode == "enroll" and not args.name:
        parser.error("enroll butuh nama")
    config = load_config(ROOT / "edge" / "config.example.yaml")
    engine = load_face_engine(config.face, ROOT / "edge" / "models")
    cam = CaptureSource(args.camera)
    cam.start()
    try:
        if args.mode == "enroll":
            return asyncio.run(run_enroll(args.name, cam, engine, config.face))
        return asyncio.run(run_verify(cam, engine, config.face, config.timeouts.face_s))
    finally:
        cam.stop()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    sys.exit(main())

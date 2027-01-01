"""Download the face (OpenCV Zoo) and OCR (PaddleOCR, ONNX by RapidOCR and PaddlePaddle) models
and YOLOX-tiny into edge/models, verifying sha256 (`make models`). All Apache-2.0 / MIT."""

import hashlib
import sys
import urllib.request
from pathlib import Path

MODELS = Path(__file__).resolve().parents[1] / "edge" / "models"
ZOO = "https://github.com/opencv/opencv_zoo/raw/main/models"
OCR = "https://huggingface.co/SWHL/RapidOCR/resolve/main"
V6_REC = (
    "https://huggingface.co/PaddlePaddle/PP-OCRv6_small_rec_onnx/resolve/"
    "b8f84f0b80c529de40b4fbb3544b84fa7233a513"
)
# sha256 from Hugging Face LFS metadata (opencv/*, SWHL/RapidOCR), i.e. not from this download
FILES = {
    "face_detection_yunet_2023mar.onnx": (
        f"{ZOO}/face_detection_yunet/face_detection_yunet_2023mar.onnx",
        "8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4",
    ),
    "face_recognition_sface_2021dec.onnx": (
        f"{ZOO}/face_recognition_sface/face_recognition_sface_2021dec.onnx",
        "0ba9fbfa01b5270c96627c4ef784da859931e02f04419c829e83484087c34e79",
    ),
    # text detector: finds plate text until a YOLOX plate model is trained (tools/anpr/TRAINING.md)
    "ch_PP-OCRv4_det_infer.onnx": (
        f"{OCR}/PP-OCRv4/ch_PP-OCRv4_det_infer.onnx",
        "d2a7720d45a54257208b1e13e36a8479894cb74155a5efe29462512d42f49da9",
    ),
    # text recognizer (anpr.ocr.model_dir) and its characters; read real plates better than v3
    "plate_rec/PP-OCRv6_small_rec.onnx": (
        f"{V6_REC}/inference.onnx",
        "5435fd747c9e0efe15a96d0b378d5bd157e9492ed8fd80edf08f30d02fa24634",
    ),
    "plate_rec/inference.yml": (
        f"{V6_REC}/inference.yml",
        # computed from this pinned revision (a plain git file, no LFS sha256)
        "ab078671bb49f06228eadccd34f1bb501e157f7a047095ffb943ba81512c77d1",
    ),
    # truck, motorcycle or people at the loop (vision/road_users.py)
    "yolox_tiny.onnx": (
        "https://github.com/Megvii-BaseDetection/YOLOX/releases/download/0.1.1rc0/yolox_tiny.onnx",
        # computed from this release's file (GitHub gives no sha256)
        "427cc366d34e27ff7a03e2899b5e3671425c262ea2291f88bb942bc1cc70b0f7",
    ),
}
# earlier downloads: the engine loads the first .onnx in plate_rec, whose order differs by OS
STALE = ("plate_rec/en_PP-OCRv3_rec_infer.onnx",)


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def fetch(name: str, url: str, digest: str) -> None:
    target = MODELS / name
    if target.exists() and sha256(target) == digest:
        print(f"ok        {name}")
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_suffix(".part")
    urllib.request.urlretrieve(url, part)
    if sha256(part) != digest:
        part.unlink()
        sys.exit(f"checksum mismatch for {name} ({url})")
    part.replace(target)
    print(f"download  {name}")


if __name__ == "__main__":
    MODELS.mkdir(exist_ok=True)
    for name, (url, digest) in FILES.items():
        fetch(name, url, digest)
    for name in STALE:
        if (MODELS / name).exists():
            (MODELS / name).unlink()
            print(f"remove    {name}")

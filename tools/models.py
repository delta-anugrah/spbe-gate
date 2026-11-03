"""Download the face models from OpenCV Zoo into edge/models, verifying sha256 (`make models`)."""

import hashlib
import sys
import urllib.request
from pathlib import Path

MODELS = Path(__file__).resolve().parents[1] / "edge" / "models"
ZOO = "https://github.com/opencv/opencv_zoo/raw/main/models"
# sha256 taken from the Hugging Face mirror's LFS metadata (opencv/*), i.e. not from this download
FILES = {
    "face_detection_yunet_2023mar.onnx": (
        f"{ZOO}/face_detection_yunet/face_detection_yunet_2023mar.onnx",
        "8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4",
    ),
    "face_recognition_sface_2021dec.onnx": (
        f"{ZOO}/face_recognition_sface/face_recognition_sface_2021dec.onnx",
        "0ba9fbfa01b5270c96627c4ef784da859931e02f04419c829e83484087c34e79",
    ),
}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def fetch(name: str, url: str, digest: str) -> None:
    target = MODELS / name
    if target.exists() and sha256(target) == digest:
        print(f"ok        {name}")
        return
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

"""Face engine from config + the model files `make models` puts in edge/models."""

from pathlib import Path

from spbe_edge.config import FaceConfig
from spbe_edge.vision.face.base import FaceEngine
from spbe_edge.vision.face.minifasnet import MiniFasNet
from spbe_edge.vision.face.sface import SFace
from spbe_edge.vision.face.yunet import YuNet

YUNET = "face_detection_yunet_2023mar.onnx"
SFACE = "face_recognition_sface_2021dec.onnx"
MINIFASNET = "minifasnet_fused.onnx"


def load_face_engine(cfg: FaceConfig, models_dir: Path) -> FaceEngine:
    if cfg.embedder != "sface":
        raise ValueError(
            f"face.embedder {cfg.embedder!r} is for benchmarks only; production uses sface"
        )
    needed = [YUNET, SFACE] + ([MINIFASNET] if cfg.liveness == "minifasnet" else [])
    if missing := [n for n in needed if not (models_dir / n).exists()]:
        raise FileNotFoundError(f"face model(s) {missing} not in {models_dir}: run `make models`")
    liveness = MiniFasNet(models_dir / MINIFASNET) if cfg.liveness == "minifasnet" else None
    return FaceEngine(YuNet(models_dir / YUNET), SFace(models_dir / SFACE), liveness)

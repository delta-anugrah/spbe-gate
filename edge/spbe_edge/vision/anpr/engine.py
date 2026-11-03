"""ANPR models from config: the YOLOX plate detector when its model exists, else the PaddleOCR
text detector; the PaddleOCR recognizer from anpr.ocr.model_dir. Files come from `make models`."""

from pathlib import Path

from spbe_edge.config import AnprConfig
from spbe_edge.vision.anpr.base import PlateDetector, PlateOcr
from spbe_edge.vision.anpr.ppocr import PpOcrDetector, PpOcrRecognizer
from spbe_edge.vision.anpr.yolox import YoloxDetector

PPOCR_DET = "ch_PP-OCRv4_det_infer.onnx"


def load_anpr(cfg: AnprConfig, base: Path) -> tuple[PlateDetector, PlateOcr]:
    """`base` is the directory the config's relative model paths start from (edge/)."""
    det_model = base / cfg.detector.model
    detector: PlateDetector
    if det_model.exists():
        detector = YoloxDetector(det_model, cfg.detector.input, cfg.detector.conf)
    elif (text_det := det_model.parent / PPOCR_DET).exists():
        detector = PpOcrDetector(text_det)
    else:
        raise FileNotFoundError(f"no plate detector ({det_model} or {text_det}): run `make models`")
    rec_dir = base / cfg.ocr.model_dir
    if not (rec_models := sorted(rec_dir.glob("*.onnx"))):
        raise FileNotFoundError(f"no recognizer .onnx in {rec_dir}: run `make models`")
    return detector, PpOcrRecognizer(rec_models[0])

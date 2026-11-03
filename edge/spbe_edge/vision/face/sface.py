"""SFace embedder (OpenCV Zoo, Apache-2.0) via cv2.FaceRecognizerSF: align, then 128-d feature."""

import threading
from pathlib import Path

import cv2
import numpy as np

from spbe_edge.vision.face.base import Embedding, FaceBox, Image


class SFace:
    name = "sface-2021dec"  # stored with each template; templates of another model are ignored
    dim = 128

    def __init__(self, model: Path) -> None:
        self._net = cv2.FaceRecognizerSF.create(str(model), "")
        self._lock = threading.Lock()

    def embed(self, img: Image, face: FaceBox) -> Embedding:
        row = np.array([*face.bbox, *face.landmarks.reshape(-1), face.score], np.float32)
        with self._lock:
            feature = self._net.feature(self._net.alignCrop(img, row))
        v = np.asarray(feature, np.float32).reshape(-1)
        return v / np.linalg.norm(v)

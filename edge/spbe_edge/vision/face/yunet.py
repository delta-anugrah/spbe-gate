"""YuNet face detector (OpenCV Zoo, MIT) through cv2.FaceDetectorYN."""

import threading
from pathlib import Path

import cv2
import numpy as np

from spbe_edge.vision.face.base import FaceBox, Image


class YuNet:
    def __init__(self, model: Path, score_threshold: float = 0.8) -> None:
        self._net = cv2.FaceDetectorYN.create(str(model), "", (320, 320), score_threshold)
        # one OpenCV net, called from executor threads of several lanes
        self._lock = threading.Lock()

    def detect(self, img: Image) -> list[FaceBox]:
        h, w = img.shape[:2]
        with self._lock:
            self._net.setInputSize((w, h))
            _, faces = self._net.detect(img)
        if faces is None:
            return []
        return [
            FaceBox(
                bbox=(int(f[0]), int(f[1]), int(f[2]), int(f[3])),
                landmarks=np.asarray(f[4:14], np.float32).reshape(5, 2),
                score=float(f[14]),
            )
            for f in faces
        ]

"""onnxruntime sessions for the vision models (plate detector + OCR, YOLOX, MiniFASNet)."""

from pathlib import Path

import onnxruntime as ort

# models run side by side; 2 threads each read a plate ~1.7x faster than one per core (6P+4E)
THREADS = 2


def session(model: Path) -> ort.InferenceSession:
    options = ort.SessionOptions()
    options.intra_op_num_threads = THREADS
    # spinning threads (the default): off saved 1.3 cores of preview CPU but read plates ~40% slower
    return ort.InferenceSession(str(model), options, providers=["CPUExecutionProvider"])

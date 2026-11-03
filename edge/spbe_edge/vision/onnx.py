"""onnxruntime sessions for the vision models (plate detector + OCR, YOLOX, MiniFASNet)."""

from pathlib import Path

import onnxruntime as ort

# Several models run at the same time (face and plate previews, plate reads). With the default of
# one thread per core they fight over the CPU: on a 6P+4E laptop 2 threads per session read a
# plate ~1.7x faster than the default, 1 or 4 threads were slower than 2.
THREADS = 2


def session(model: Path) -> ort.InferenceSession:
    options = ort.SessionOptions()
    options.intra_op_num_threads = THREADS
    # threads keep spinning (the default): turning it off cut the plate preview's CPU 316 -> 183%
    # of a core but made a plate read ~40% slower (1.2 -> 1.7 s)
    return ort.InferenceSession(str(model), options, providers=["CPUExecutionProvider"])

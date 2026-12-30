"""What the tablet draws over the face preview (vision/face/preview.py): the face's box as shares of
the frame and what to fix, never drawn into the picture itself."""

from pathlib import Path

import numpy as np
from helpers import face_box

from spbe_edge.config import load_config
from spbe_edge.vision.face.preview import seen
from spbe_edge.vision.face.quality import Quality
from spbe_edge.vision.face.verifier import FrameAnalysis

CFG = load_config(Path(__file__).parents[1] / "config.example.yaml").face  # live_threshold 0.80
FRAME = np.zeros((200, 400, 3), np.uint8)  # 2:1
GOOD = Quality(None, 0.0, 100.0, 120.0, 1.0)


def test_a_good_live_face_is_ready_with_its_box_as_shares_of_the_frame() -> None:
    s = seen(FRAME, FrameAnalysis(face_box(), GOOD, 0.93), CFG)  # box 50, 50, 100 x 100

    assert (s.box, s.ratio, s.ok, s.reason) == ((0.125, 0.25, 0.25, 0.5), 2.0, True, None)


def test_says_what_to_fix_with_the_face_still_boxed() -> None:
    too_small = Quality("TOO_SMALL", 0.0, 100.0, 120.0, 1.0)
    small = seen(FRAME, FrameAnalysis(face_box(), too_small), CFG)
    flat = seen(FRAME, FrameAnalysis(face_box(), GOOD, 0.55), CFG)

    assert (small.ok, small.reason, small.box is not None) == (False, "TOO_SMALL", True)
    assert (flat.ok, flat.reason) == (False, "DETECTING")  # no liveness verdict on screen


def test_no_face_has_no_box() -> None:
    s = seen(FRAME, FrameAnalysis(None, None), CFG)

    assert (s.box, s.ok, s.reason) == (None, False, "NO_FACE")

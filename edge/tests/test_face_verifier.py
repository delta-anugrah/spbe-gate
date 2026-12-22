import time

import numpy as np
from helpers import FACE_CFG, ListSource, Scripted, flat, textured

from spbe_edge.vision.face.base import Embedding, FaceBox, FaceEngine, Image
from spbe_edge.vision.face.verifier import analyze_frame, verify

A, B, NOBODY = (1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)


def template(v: tuple[float, ...]) -> Embedding:
    return np.array(v, np.float32)


CANDIDATES = {"AMT-001": [template(A)], "AMT-002": [template(B)]}


def frames(tag: int, n: int) -> list[Image]:
    return [textured(tag=tag, seed=i) for i in range(n)]


def deadline(s: float = 0.3) -> float:
    return time.monotonic() + s


class NoEmbedder:
    name, dim = "none", 3

    def embed(self, img: Image, face: FaceBox) -> Embedding:
        raise AssertionError("embedded a frame with nobody to compare it with")


def test_frame_is_not_embedded_when_there_is_nobody_to_compare_with() -> None:
    # the preview and the enrollment capture check every frame this way
    s = Scripted({0: (1, A, 0.95)})

    a = analyze_frame(textured(), {}, FACE_CFG, FaceEngine(s, NoEmbedder(), s))

    assert a.valid and a.live == 0.95 and a.crew_id is None


async def test_match_as_soon_as_a_full_window_of_live_frames_votes_for_one_crew() -> None:
    engine = Scripted({1: (1, A, 0.95)}).engine()
    start = time.monotonic()

    r = await verify(ListSource(frames(1, 7)), CANDIDATES, FACE_CFG, deadline(5.0), engine)

    assert (r.reason, r.crew_id, r.frames_used) == ("MATCH", "AMT-001", 7)
    assert r.score > 0.99 and r.live_score == 0.95 and r.best_frame is not None
    assert time.monotonic() - start < 2.0  # returned on the 7th frame, not at the deadline


async def test_no_match_when_the_face_belongs_to_no_candidate() -> None:
    engine = Scripted({1: (1, NOBODY, 0.95)}).engine()

    r = await verify(ListSource(frames(1, 7)), CANDIDATES, FACE_CFG, deadline(), engine)

    assert (r.reason, r.crew_id) == ("NO_MATCH", None)


async def test_not_live_when_median_liveness_is_below_threshold() -> None:
    engine = Scripted({1: (1, A, 0.3)}).engine()

    r = await verify(ListSource(frames(1, 7)), CANDIDATES, FACE_CFG, deadline(), engine)

    assert (r.reason, r.crew_id, r.live_score) == ("NOT_LIVE", None, 0.3)


async def test_no_face_when_nothing_is_ever_detected() -> None:
    engine = Scripted({1: (0, A, 0.95)}).engine()

    r = await verify(ListSource(frames(1, 7)), CANDIDATES, FACE_CFG, deadline(), engine)

    assert (r.reason, r.frames_used, r.hint) == ("NO_FACE", 0, "NO_FACE")


async def test_hint_is_the_most_common_reason_frames_did_not_count() -> None:
    engine = Scripted({1: (0, A, 0.95), 2: (1, A, 0.95)}).engine()
    images = frames(1, 1) + [flat(tag=2) for _ in range(3)]  # 1 without a face, 3 blurry

    r = await verify(ListSource(images), CANDIDATES, FACE_CFG, deadline(), engine)

    assert (r.reason, r.hint) == ("NO_FACE", "BLUR")


async def test_no_hint_on_a_match_or_when_no_frame_was_rejected() -> None:
    engine = Scripted({1: (1, A, 0.95), 2: (1, A, 0.95)}).engine()
    blurry = [flat(tag=2) for _ in range(3)]

    source = ListSource(blurry + frames(1, 7))

    match = await verify(source, CANDIDATES, FACE_CFG, deadline(5.0), engine)
    short = await verify(ListSource(frames(1, 3)), CANDIDATES, FACE_CFG, deadline(), engine)

    assert (match.reason, match.hint) == ("MATCH", None)
    assert (short.reason, short.hint) == ("TIMEOUT", None)


async def test_timeout_when_too_few_valid_frames_arrive_before_the_deadline() -> None:
    engine = Scripted({1: (1, A, 0.95)}).engine()

    r = await verify(ListSource(frames(1, 3)), CANDIDATES, FACE_CFG, deadline(), engine)

    assert (r.reason, r.frames_used) == ("TIMEOUT", 3)


async def test_low_quality_frames_do_not_count_toward_the_window() -> None:
    engine = Scripted({1: (1, A, 0.95), 2: (1, A, 0.95)}).engine()
    blurry = [flat(tag=2) for _ in range(3)]

    r = await verify(ListSource(blurry + frames(1, 7)), CANDIDATES, FACE_CFG, deadline(5.0), engine)

    assert (r.reason, r.frames_used) == ("MATCH", 7)


async def test_crew_with_most_votes_wins_when_two_crews_pass_the_threshold() -> None:
    engine = Scripted({1: (1, A, 0.95), 2: (1, B, 0.95)}).engine()
    images = frames(2, 3) + frames(1, 4)

    r = await verify(ListSource(images), CANDIDATES, FACE_CFG, deadline(5.0), engine)

    assert (r.reason, r.crew_id) == ("MATCH", "AMT-001")


async def test_best_of_a_crews_templates_is_used() -> None:
    engine = Scripted({1: (1, A, 0.95)}).engine()
    candidates = {"AMT-001": [template(B), template(A)]}

    r = await verify(ListSource(frames(1, 7)), candidates, FACE_CFG, deadline(5.0), engine)

    assert (r.reason, r.crew_id) == ("MATCH", "AMT-001")

"""1:few face verification (SPEC-EDGE §6.3): good frames vote in a sliding window until a deadline.

MATCH when one candidate wins >= min_votes frames at >= match_threshold and the window's median
liveness >= live_threshold, or earlier, before the window fills, when every frame so far (at least
min_votes) votes for one candidate and is live. Otherwise, at the deadline: NO_FACE (no good frame
at all), TIMEOUT (window never filled), NOT_LIVE, or NO_MATCH, with a `hint`: why most rejected
frames did not count."""

import asyncio
import dataclasses
import statistics
import time
from collections import Counter, deque
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Literal

from spbe_edge.config import FaceConfig
from spbe_edge.devices.base import FrameSource
from spbe_edge.vision.face.base import Embedding, FaceBox, FaceEngine, Image, largest
from spbe_edge.vision.face.quality import Quality, check_quality

Reason = Literal["MATCH", "NO_MATCH", "NOT_LIVE", "NO_FACE", "TIMEOUT"]
Candidates = Mapping[str, Sequence[Embedding]]
POLL_S = 0.02


@dataclass(frozen=True)
class FrameAnalysis:
    face: FaceBox | None
    quality: Quality | None
    live: float = 0.0
    crew_id: str | None = None  # best-scoring candidate, even below the threshold
    score: float = 0.0
    faces: int = 1  # in the frame; `face` is the largest

    @property
    def valid(self) -> bool:
        return self.quality is not None and self.quality.ok


@dataclass(frozen=True)
class VerifyResult:
    crew_id: str | None
    score: float
    live_score: float
    frames_used: int
    reason: Reason
    # a match: its best frame; else one that shows why it failed (face_failures.py keeps it)
    best_frame: Image | None = None
    hint: str | None = None  # most common reason a frame did not count (quality code or NO_FACE)


def analyze_frame(
    img: Image, candidates: Candidates, cfg: FaceConfig, engine: FaceEngine
) -> FrameAnalysis:
    faces = engine.detector.detect(img)
    face = largest(faces)
    if face is None:
        return FrameAnalysis(None, None)
    quality = check_quality(img, face, cfg)
    if not quality.ok:
        return FrameAnalysis(face, quality, faces=len(faces))
    live = engine.liveness.score(img, face) if engine.liveness else 1.0
    if not candidates:  # preview, enrollment capture: skip the embedder's ~13 ms a frame
        return FrameAnalysis(face, quality, live, faces=len(faces))
    emb = engine.embedder.embed(img, face)
    crew_id, score = None, 0.0
    for cid, templates in candidates.items():
        s = max((float(t @ emb) for t in templates), default=0.0)
        if s > score:
            crew_id, score = cid, s
    return FrameAnalysis(face, quality, live, crew_id, score, len(faces))


async def verify(
    source: FrameSource,
    candidates: Candidates,
    cfg: FaceConfig,
    deadline: float,
    engine: FaceEngine,
) -> VerifyResult:
    """`deadline` is a time.monotonic() value. Model work runs in the default executor."""
    loop = asyncio.get_running_loop()
    window: deque[tuple[FrameAnalysis, Image]] = deque(maxlen=cfg.window_frames)
    used, last_ts = 0, None
    rejected: Counter[str] = Counter()
    shots: dict[str, Image] = {}  # the last frame rejected for each reason
    while time.monotonic() < deadline:
        latest = source.latest()
        if latest is None or latest[1] == last_ts:
            await asyncio.sleep(POLL_S)
            continue
        img, last_ts = latest
        a = await loop.run_in_executor(None, analyze_frame, img, candidates, cfg, engine)
        if not a.valid:
            why = a.quality.reason if a.quality and a.quality.reason else "NO_FACE"
            rejected[why] += 1
            shots[why] = img
            continue
        window.append((a, img))
        used += 1
        if len(window) >= cfg.min_votes and (match := _match(window, used, cfg)):
            return match
    hint = rejected.most_common(1)[0][0] if rejected else None
    shot: Image | None = None
    if hint and len(window) < cfg.window_frames:
        shot = shots[hint]
    elif window:  # enough good frames, or nothing rejected: the one nearest to a match
        shot = max(window, key=lambda p: p[0].score)[1]
    return dataclasses.replace(_no_match(window, used, cfg), hint=hint, best_frame=shot)


def _match(
    window: deque[tuple[FrameAnalysis, Image]], used: int, cfg: FaceConfig
) -> VerifyResult | None:
    votes = Counter(a.crew_id for a, _ in window if a.crew_id and a.score >= cfg.match_threshold)
    if not votes:
        return None
    crew_id, n = votes.most_common(1)[0]
    full = len(window) == cfg.window_frames
    # a ~3 fps tablet often sends too few good frames to fill the window in face_s (2026-12-23)
    if not full and n < len(window):
        return None
    lives = [a.live for a, _ in window]
    live = statistics.median(lives) if full else min(lives)
    if n < cfg.min_votes or live < cfg.live_threshold:
        return None
    best, best_img = max(
        ((a, img) for a, img in window if a.crew_id == crew_id), key=lambda p: p[0].score
    )
    return VerifyResult(crew_id, best.score, live, used, "MATCH", best_img)


def _no_match(
    window: deque[tuple[FrameAnalysis, Image]], used: int, cfg: FaceConfig
) -> VerifyResult:
    if used == 0:
        return VerifyResult(None, 0.0, 0.0, 0, "NO_FACE")
    live = statistics.median(a.live for a, _ in window)
    score = max(a.score for a, _ in window)
    if len(window) < cfg.window_frames:
        return VerifyResult(None, score, live, used, "TIMEOUT")
    return VerifyResult(
        None, score, live, used, "NOT_LIVE" if live < cfg.live_threshold else "NO_MATCH"
    )

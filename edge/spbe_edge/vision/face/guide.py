"""Guided enrollment (SPEC-EDGE §6.4): what the tablet shows while the edge takes the frontal
photos, and the head turns asked after them. A real head swings its nose across its eyes; a photo
held up and turned hardly moves it (2-8.5° for a 15-45° turn), so it never makes a turn. Turning the
wrong way fails at once: a replayed video must turn in the random order asked."""

import secrets
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Literal

from spbe_edge.config import FaceConfig
from spbe_edge.vision.face.base import Embedding, FaceEngine, Image, largest
from spbe_edge.vision.face.quality import estimate_yaw

Turn = Literal["LEFT", "RIGHT"]
TURN_DEG = 20.0  # the turn asked, from the crew's own front
FRONT_DEG = 10.0  # back to the front: the next turn counts from there
SIGN: dict[Turn, float] = {"LEFT": 1.0, "RIGHT": -1.0}  # estimate_yaw > 0: turned to its left


def random_turns() -> tuple[Turn, ...]:
    turns: list[Turn] = ["LEFT", "RIGHT"]
    secrets.SystemRandom().shuffle(turns)
    return tuple(turns)


@dataclass
class Progress:
    """A guided enrollment as the tablet shows it."""

    turns: tuple[Turn, ...]
    needed: int  # frontal photos
    photos: int = 0
    step: Literal["FRONT", "LEFT", "RIGHT"] = "FRONT"
    hint: str | None = None  # why the last frame did not count, as a reason code


@dataclass
class Challenge:
    """The head turns, in order, each measured from the crew's front (their frontal photos' yaw)."""

    turns: tuple[Turn, ...]
    front_yaw: float
    done: int = 0
    _ready: bool = field(default=False, init=False)  # facing the front since the last turn

    @property
    def step(self) -> Turn | None:
        return self.turns[self.done] if self.done < len(self.turns) else None

    def see(self, yaw: float) -> bool:
        """One frame of the crew's face; False when it turned the wrong way."""
        turned = yaw - self.front_yaw
        if abs(turned) < FRONT_DEG:
            self._ready = True
        elif self._ready and abs(turned) >= TURN_DEG and (step := self.step) is not None:
            if turned * SIGN[step] < 0:
                return False
            self.done, self._ready = self.done + 1, False
        return True


def look(
    img: Image, photographed: Sequence[Embedding], cfg: FaceConfig, engine: FaceEngine
) -> tuple[str | None, float]:
    """One frame of the turns: why it does not count (NO_FACE | TOO_SMALL | NOT_SAME_FACE) or None,
    and the face's yaw. No quality gate or liveness: a turned face fails both, the photos passed."""
    face = largest(engine.detector.detect(img))
    if face is None:
        return "NO_FACE", 0.0
    if face.bbox[2] < cfg.min_face_px:
        return "TOO_SMALL", 0.0
    emb = engine.embedder.embed(img, face)
    if max(float(t @ emb) for t in photographed) < cfg.match_threshold:
        return "NOT_SAME_FACE", 0.0
    return None, estimate_yaw(face.landmarks)

"""Enrollment (SPEC-EDGE §6.4): 3-5 photos; every photo must pass detection, quality and liveness.

Returns embeddings only. The caller encrypts them (crypto.py) and keeps no photo unless
face.keep_enrollment_photos is set (CLAUDE.md hard rule 2)."""

import statistics
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from spbe_edge.config import FaceConfig
from spbe_edge.vision.face.base import Embedding, FaceEngine, Image
from spbe_edge.vision.face.quality import check_quality


class EnrollError(ValueError):
    """reason: PHOTO_COUNT | NO_FACE | MULTIPLE_FACES | NOT_LIVE | a quality reason.
    photo is 1-based."""

    def __init__(self, reason: str, photo: int | None = None) -> None:
        super().__init__(f"photo {photo}: {reason}" if photo else reason)
        self.reason, self.photo = reason, photo


@dataclass(frozen=True)
class Template:
    embedding: Embedding
    quality: float  # detector confidence of the enrolled face


def enroll(photos: Sequence[Image], engine: FaceEngine, cfg: FaceConfig) -> list[Template]:
    if not 3 <= len(photos) <= 5:
        raise EnrollError("PHOTO_COUNT")
    templates: list[Template] = []
    for i, img in enumerate(photos, start=1):
        faces = engine.detector.detect(img)
        if not faces:
            raise EnrollError("NO_FACE", i)
        if len(faces) > 1:
            raise EnrollError("MULTIPLE_FACES", i)
        face = faces[0]
        if (reason := check_quality(img, face, cfg).reason) is not None:
            raise EnrollError(reason, i)
        if engine.liveness and engine.liveness.score(img, face) < cfg.live_threshold:
            raise EnrollError("NOT_LIVE", i)
        template = Template(engine.embedder.embed(img, face), face.score)
        # two people's photos in one enrollment would pass as either, and slip by registered_as
        if templates and float(templates[0].embedding @ template.embedding) < cfg.match_threshold:
            raise EnrollError("NOT_SAME_FACE", i)
        templates.append(template)
    return templates


def registered_as(
    photos: Sequence[Embedding], crews: Mapping[str, Sequence[Embedding]], threshold: float
) -> str | None:
    """The crew id whose face these photos already are: the best median score over the photos, at
    least `threshold` (one odd photo neither makes nor breaks a match). None: a new face."""
    best, best_score = None, threshold
    for crew_id, templates in crews.items():
        score = statistics.median(max(float(t @ p) for t in templates) for p in photos)
        if score >= best_score:
            best, best_score = crew_id, score
    return best

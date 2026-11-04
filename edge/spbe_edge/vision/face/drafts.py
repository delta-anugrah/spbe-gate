"""Faces captured before the crew is saved (registration: the face first, then the name). Only
the embeddings, in memory, one use each, gone after TTL_S: an abandoned registration leaves
nothing behind (UU PDP)."""

import secrets
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime

from spbe_edge.vision.face.enroll import Template

TTL_S = 600.0  # time to fill in the crew form


@dataclass(frozen=True)
class FaceDraft:
    templates: Sequence[Template]
    consent_at: datetime  # the crew agreed before the capture
    expires: float  # clock() value


class FaceDrafts:
    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._drafts: dict[str, FaceDraft] = {}

    def put(self, templates: Sequence[Template], consent_at: datetime) -> str:
        self._prune()
        token = secrets.token_urlsafe(16)
        self._drafts[token] = FaceDraft(templates, consent_at, self._clock() + TTL_S)
        return token

    def take(self, token: str) -> FaceDraft | None:
        """Removed as it is taken: one crew per captured face. back() it if saving failed."""
        self._prune()
        return self._drafts.pop(token, None)

    def back(self, token: str, draft: FaceDraft) -> None:
        self._drafts[token] = draft

    def _prune(self) -> None:
        now = self._clock()
        for token in [t for t, d in self._drafts.items() if d.expires <= now]:
            del self._drafts[token]

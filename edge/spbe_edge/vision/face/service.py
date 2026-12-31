"""The face check of the gate lanes (SPEC-EDGE §2, §6.3): each face/request on the bus is answered
with the lane camera's frames checked against every active crew's templates (verifier.py),
published on `face`; a match with a crew that may not drive the truck is marked `outsider`. A
failed check leaves one picture on the PC (face_failures.py); each check logs one line of its
outcome and figures, never a picture, a template or who it was."""

import asyncio
import logging
import time
import uuid
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from spbe_edge.bus import Bus
from spbe_edge.clock import Clock
from spbe_edge.config import LaneConfig, Settings
from spbe_edge.devices.camera import CameraRegistry
from spbe_edge.face_failures import keep_failure
from spbe_edge.topics import FACE, FACE_REQUEST, FaceRequest, FaceResult
from spbe_edge.vision.face.base import FaceEngine
from spbe_edge.vision.face.templates import load_templates
from spbe_edge.vision.face.verifier import verify

log = logging.getLogger(__name__)
# reason, crew, score, live score, hint, frames used
Answer = tuple[str, uuid.UUID | None, float, float, str | None, int]


@dataclass(frozen=True)
class FaceService:
    cfg: Settings
    sessions: async_sessionmaker[AsyncSession]
    engine: FaceEngine
    cameras: CameraRegistry
    key: bytes  # FACE_TEMPLATE_KEY; never logged
    bus: Bus
    clock: Clock

    async def run(self) -> None:
        """Answer the requests of every lane with a face camera, until cancelled."""
        async with asyncio.TaskGroup() as tasks:
            for lane in self.cfg.lanes:
                if lane.face_camera is not None:
                    tasks.create_task(self._serve(lane))

    async def _serve(self, lane: LaneConfig) -> None:
        with self.bus.subscribe(lane.id, FACE_REQUEST) as requests:
            async for ask in requests:
                await self._answer(lane, ask)

    async def _answer(self, lane: LaneConfig, ask: FaceRequest) -> None:
        start = time.monotonic()
        try:
            reason, crew_id, score, live, hint, used = await self._check(lane, ask)
        except Exception:  # the lane must not wait for an answer that never comes
            log.exception("face check failed on lane %s", lane.id)
            reason, crew_id, score, live, hint, used = "TIMEOUT", None, 0.0, 0.0, None, 0
        log.info(
            "face check lane=%s reason=%s hint=%s frames=%d score=%.2f live=%.2f took=%.2fs",
            lane.id,
            reason,
            hint,
            used,
            score,
            live,
            time.monotonic() - start,
        )
        answer = FaceResult(
            ts=self.clock.now(),
            attempt_id=ask.visit_attempt_id,
            reason=reason,
            crew_id=crew_id,
            score=score,
            live_score=live,
            hint=hint,
            outsider=crew_id is not None and crew_id not in ask.candidates,
        )
        self.bus.publish(lane.id, FACE, answer)

    async def _check(self, lane: LaneConfig, ask: FaceRequest) -> Answer:
        async with self.sessions() as s:
            # everyone's: against its own crews alone, another company's reads as a lookalike
            templates = await load_templates(s, self.engine.embedder.name, self.key, None)
        enrolled = any(str(c) in templates for c in ask.candidates)
        if not enrolled or lane.face_camera is None:
            return "NO_CANDIDATES", None, 0.0, 0.0, None, 0
        camera = self.cameras.get(lane.face_camera)
        deadline = time.monotonic() + ask.timeout_s
        r = await verify(camera, templates, self.cfg.face, deadline, self.engine)
        if r.reason != "MATCH":
            await keep_failure(self.cfg.evidence, "gate", r.reason, r.best_frame, r.hint)
        crew = uuid.UUID(r.crew_id) if r.crew_id else None
        return r.reason, crew, r.score, r.live_score, r.hint, r.frames_used

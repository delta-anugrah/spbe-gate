"""The face check of the gate lanes (SPEC-EDGE §2, §6.3): each face/request on the bus is answered
with the lane camera's frames checked against the candidates' templates (verifier.py), published
on `face`. Frames stay in memory; nothing about a face is logged."""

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
from spbe_edge.topics import FACE, FACE_REQUEST, FaceRequest, FaceResult
from spbe_edge.vision.face.base import FaceEngine
from spbe_edge.vision.face.templates import load_templates
from spbe_edge.vision.face.verifier import verify

log = logging.getLogger(__name__)
Answer = tuple[str, uuid.UUID | None, float, float]  # reason, crew, score, live score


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
        try:
            reason, crew_id, score, live = await self._check(lane, ask)
        except Exception:  # the lane must not wait for an answer that never comes
            log.exception("face check failed on lane %s", lane.id)
            reason, crew_id, score, live = "TIMEOUT", None, 0.0, 0.0
        answer = FaceResult(
            ts=self.clock.now(),
            attempt_id=ask.visit_attempt_id,
            reason=reason,
            crew_id=crew_id,
            score=score,
            live_score=live,
        )
        self.bus.publish(lane.id, FACE, answer)

    async def _check(self, lane: LaneConfig, ask: FaceRequest) -> Answer:
        async with self.sessions() as s:
            templates = await load_templates(s, self.engine.embedder.name, self.key, ask.candidates)
        if not templates or lane.face_camera is None:
            return "NO_CANDIDATES", None, 0.0, 0.0
        camera = self.cameras.get(lane.face_camera)
        deadline = time.monotonic() + ask.timeout_s
        r = await verify(camera, templates, self.cfg.face, deadline, self.engine)
        return r.reason, uuid.UUID(r.crew_id) if r.crew_id else None, r.score, r.live_score

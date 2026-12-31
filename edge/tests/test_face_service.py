"""The face service's answer and its log line (SPEC-EDGE §6.3): no DB, no camera, no models."""

import logging
import uuid
from contextlib import nullcontext
from dataclasses import dataclass
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any, cast

import numpy as np
import pytest
from helpers import FACE_CFG, ListSource, Scripted, textured

from spbe_edge.bus import Bus
from spbe_edge.clock import FakeClock
from spbe_edge.config import EvidenceConfig, LaneConfig
from spbe_edge.topics import FACE, FaceRequest
from spbe_edge.vision.face.base import Embedding
from spbe_edge.vision.face.service import Answer, FaceService

CREW = uuid.uuid4()
KEY = b"never-logged-key"


@dataclass(frozen=True)
class Checked(FaceService):
    """The check's outcome given; _answer is what is under test."""

    outcome: Answer = ("MATCH", CREW, 0.876, 0.912, None, 7)

    async def _check(self, lane: LaneConfig, ask: FaceRequest) -> Answer:
        return self.outcome


def service(outcome: Answer) -> Checked:
    none = cast(Any, None)
    clock = FakeClock(datetime(2026, 12, 22, tzinfo=UTC))
    return Checked(none, none, none, none, KEY, Bus(), clock, outcome)


async def answer(svc: FaceService, candidates: tuple[uuid.UUID, ...] = (CREW,)) -> Any:
    lane = cast(LaneConfig, SimpleNamespace(id="in-1", face_camera="tablet"))
    ask = FaceRequest(visit_attempt_id=uuid.uuid4(), candidates=list(candidates), timeout_s=0.3)
    with svc.bus.subscribe("in-1", FACE) as got:
        await svc._answer(lane, ask)
        return got.get_nowait()


async def test_one_log_line_per_check_without_who_it_was(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO, "spbe_edge.vision.face.service")

    r = await answer(service(("MATCH", CREW, 0.876, 0.912, None, 7)))

    assert (r.reason, r.crew_id) == ("MATCH", CREW)
    [line] = [rec.getMessage() for rec in caplog.records]
    assert "lane=in-1 reason=MATCH hint=None frames=7 score=0.88 live=0.91" in line
    assert str(CREW) not in caplog.text and KEY.decode() not in caplog.text


async def test_the_hint_reaches_the_lane(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO, "spbe_edge.vision.face.service")

    r = await answer(service(("NO_MATCH", None, 0.31, 0.8, "YAW", 4)))

    assert (r.reason, r.hint) == ("NO_MATCH", "YAW")
    assert "reason=NO_MATCH hint=YAW frames=4" in caplog.text


# --- everyone's face is compared, whoever may drive the truck (Abel 2026-12-31) ------------------

OTHER = uuid.uuid4()  # a crew of another company
MINE, THEIRS = (1.0, 0.0, 0.0), (0.0, 1.0, 0.0)


def looking(
    face: tuple[float, ...], enrolled: dict[uuid.UUID, tuple[float, ...]], mp: pytest.MonkeyPatch
) -> FaceService:
    """The service with the `enrolled` faces stored and `face` in front of the camera."""

    async def load(_s: Any, _model: str, _key: bytes, ids: Any) -> dict[str, list[Embedding]]:
        return {
            str(c): [np.array(v, np.float32)]
            for c, v in enrolled.items()
            if ids is None or c in ids
        }

    mp.setattr("spbe_edge.vision.face.service.load_templates", load)
    cfg = cast(Any, SimpleNamespace(face=FACE_CFG, evidence=EvidenceConfig()))
    camera = ListSource([textured(tag=1, seed=i) for i in range(FACE_CFG.window_frames)])
    cameras = cast(Any, SimpleNamespace(get=lambda _camera: camera))
    engine = Scripted({1: (1, face, 0.95)}).engine()
    clock = FakeClock(datetime(2026, 12, 31, tzinfo=UTC))
    return FaceService(cfg, cast(Any, nullcontext), engine, cameras, KEY, Bus(), clock)


async def test_another_companys_crew_is_not_taken_for_its_lookalike_in_the_trucks(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    lookalike = (0.53, 0.848, 0.0)  # 0.53 like the truck's own crew, as two real crews were

    r = await answer(looking(lookalike, {CREW: MINE, OTHER: THEIRS}, monkeypatch))

    assert (r.reason, r.crew_id, r.outsider) == ("MATCH", OTHER, True)


async def test_the_trucks_own_crew_is_no_outsider(monkeypatch: pytest.MonkeyPatch) -> None:
    r = await answer(looking(MINE, {CREW: MINE, OTHER: THEIRS}, monkeypatch))

    assert (r.reason, r.crew_id, r.outsider) == ("MATCH", CREW, False)


async def test_a_truck_whose_crews_have_no_face_is_said_so(monkeypatch: pytest.MonkeyPatch) -> None:
    r = await answer(looking(THEIRS, {OTHER: THEIRS}, monkeypatch))

    assert (r.reason, r.crew_id, r.outsider) == ("NO_CANDIDATES", None, False)


async def test_a_face_only_0_42_like_a_crew_is_nobodys(monkeypatch: pytest.MonkeyPatch) -> None:
    r = await answer(looking((0.42, 0.0, 0.9075), {CREW: MINE}, monkeypatch))

    assert (r.reason, r.crew_id) == ("NO_MATCH", None)

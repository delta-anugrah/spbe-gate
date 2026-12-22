"""The face service's answer and its log line (SPEC-EDGE §6.3): no DB, no camera, no models."""

import logging
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any, cast

import pytest

from spbe_edge.bus import Bus
from spbe_edge.clock import FakeClock
from spbe_edge.config import LaneConfig
from spbe_edge.topics import FACE, FaceRequest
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


async def answer(svc: Checked) -> Any:
    lane = cast(LaneConfig, SimpleNamespace(id="in-1"))
    ask = FaceRequest(visit_attempt_id=uuid.uuid4(), candidates=[CREW], timeout_s=15)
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

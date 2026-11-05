"""The lane scenarios of SPEC-EDGE §9 (tests/scenarios/*.yaml): each one played on the sim devices
and a fake clock against the seeded DB, then held to its `expect`."""

from collections import Counter
from pathlib import Path

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from spbe_edge.db import models as m
from spbe_edge.sim.scenario import Played, differences

SCENARIOS = Path(__file__).parent / "scenarios"
REQUIRED = {  # SPEC-EDGE §9 but offline_then_sync, which comes with the sync (M8)
    "receiving_happy",
    "dispatch_happy",
    "exit_receiving_happy",
    "exit_dispatch_happy",
    "anpr_miss_warn",
    "plate_rfid_mismatch_override_allow",
    "vehicle_unknown_reject",
    "doc_expired_hold",
    "face_mismatch_block",
    "liveness_fail_block",
    "face_timeout_warn",
    "checklist_fail",
    "vehicle_reverses",
    "exit_qty_mismatch",
    "exit_no_open_visit",
    "barrier_close_blocked_by_loop",
}


def test_every_scenario_the_spec_asks_for_is_there() -> None:
    assert {p.stem for p in SCENARIOS.glob("*.yaml")} == REQUIRED


@pytest.mark.parametrize("name", sorted(REQUIRED))
async def test_scenario(name: str, run_scenario: Played) -> None:
    scenario, outcome = await run_scenario(SCENARIOS / f"{name}.yaml")

    assert differences(scenario.expect, outcome) == {}


async def test_each_change_reaches_the_outbox_with_its_row(
    run_scenario: Played, db: async_sessionmaker[AsyncSession]
) -> None:
    await run_scenario(SCENARIOS / "receiving_happy.yaml")

    async with db() as s:
        rows = list(await s.scalars(select(m.Outbox)))
        visit = await s.scalar(select(m.Visit))
    kinds = Counter(r.kind for r in rows)
    sent_visit = next(r.payload for r in rows if r.kind == "visits")

    assert visit is not None
    assert kinds["gate_events"] >= 7  # a STATE_CHANGE per step, the barrier opening
    assert kinds["visits"] == 1 and kinds["checklists"] == 1 and kinds["attempts"] >= 2
    assert (sent_visit["id"], sent_visit["state"]) == (str(visit.id), "IN_SITE")
    assert all(r.sent_at is None for r in rows)  # waiting for the uplink (M8)

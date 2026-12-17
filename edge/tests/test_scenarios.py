"""The lane scenarios of SPEC-EDGE §9 (tests/scenarios/*.yaml): each one played on the sim devices
and a fake clock against the seeded DB, then held to its `expect`."""

from pathlib import Path

import pytest
from helpers import valid
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from test_outbox import sent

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
    "doc_typed_number",  # the SPA number typed with stray spaces and case (2026-12-16)
    "focus_in_no_document",  # the gate alone (gate_settings off), 2026-12-07
    "focus_exit_no_unloading",
    "rfid_in_vehicle_inside_ignored",  # a tag on the wrong side of the gate, 2026-12-15
    "rfid_out_vehicle_outside_ignored",
    # one lane used both ways, IN and OUT on one barrier portal and loop (2026-12-17)
    "gate_entry_not_read_at_exit",
    "gate_two_trucks_both_ways",
    "gate_exit_stops_under_barrier",
    "gate_exit_stops_short",
}


def test_every_scenario_the_spec_asks_for_is_there() -> None:
    assert {p.stem for p in SCENARIOS.glob("*.yaml")} == REQUIRED


async def test_documents_in_use_and_consumed_reach_the_outbox(
    run_scenario: Played, db: async_sessionmaker[AsyncSession]
) -> None:
    # exit_receiving_happy lets the skid tank in first (its SPA goes IN_USE), then out (CONSUMED)
    await run_scenario(SCENARIOS / "exit_receiving_happy.yaml")

    async with db() as s:
        doc = await s.scalar(
            select(m.Document).where(m.Document.type == "SPA", m.Document.status == "CONSUMED")
        )
        assert doc is not None
        payloads = [r.payload for r in await sent(s, "documents", doc.id)]
    statuses = [p["status"] for p in payloads]
    assert statuses.index("IN_USE") < statuses.index("CONSUMED") and statuses[-1] == "CONSUMED"
    for p in payloads:
        valid("dokumen", p)


@pytest.mark.parametrize("name", sorted(REQUIRED))
async def test_scenario(name: str, run_scenario: Played) -> None:
    scenario, outcome = await run_scenario(SCENARIOS / f"{name}.yaml")

    assert differences(scenario.expect, outcome) == {}

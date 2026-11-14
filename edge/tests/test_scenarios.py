"""The lane scenarios of SPEC-EDGE §9 (tests/scenarios/*.yaml): each one played on the sim devices
and a fake clock against the seeded DB, then held to its `expect`."""

from pathlib import Path

import pytest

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

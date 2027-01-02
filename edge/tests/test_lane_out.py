"""Lane OUT decisions (SPEC-EDGE §4.2), event by event: the vehicle's open visit, what must be
recorded before it leaves, the amount for the Good Received / Good Issue."""

import uuid
from collections.abc import Sequence
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

from spbe_edge.orchestrator.controller import _transaction
from spbe_edge.orchestrator.lane_in import (
    CloseVisit,
    DocRef,
    EndAttempt,
    LoadVisit,
    Rules,
    Say,
    State,
    VehicleRef,
)
from spbe_edge.orchestrator.lane_out import LaneOut, VisitRef

T0 = datetime(2026, 11, 4, 9, 0, tzinfo=UTC)
SKID = VehicleRef(uuid.uuid4(), "B 9123 KXA", "SKID_TANK")
TRUCK = VehicleRef(uuid.uuid4(), "D 8123 ABC", "AGENT_TRUCK")
SPA = DocRef(uuid.uuid4(), "SPA", "SPA-2026-000123", 15000, "KG")
LO = DocRef(uuid.uuid4(), "LO", "LO-2026-000456", 560, "CYL")
UNLOADED = VisitRef(uuid.uuid4(), "RECEIVING", SPA, unloading_done=True, qc_done=False)
FILLED = VisitRef(uuid.uuid4(), "DISPATCH", LO, unloading_done=False, qc_done=True)


def lane(enforcement: str = "block") -> LaneOut:
    return LaneOut(Rules(enforcement, False, identify_s=6, checklist_s=300, face_s=15))


def at(s: float) -> datetime:
    return T0 + timedelta(seconds=s)


def state(g: LaneOut) -> State:  # read through a call: mypy keeps no narrowing across events
    return g.state


def identified(g: LaneOut, vehicle: VehicleRef = SKID) -> list[object]:
    g.arrive(at(0))
    g.rfid(at(0.3), "E28011700000020A1B2C3D01", vehicle)
    return list(g.plate(at(0.8), vehicle.plate, vehicle))


def test_an_unloaded_skid_tank_leaves_with_its_good_received() -> None:
    g = lane()

    assert LoadVisit(SKID) in identified(g) and state(g) is State.VISIT_CHECK
    g.visit_found(at(1), UNLOADED)
    assert (state(g), g.flow, g.document) == (State.EXIT_CHECK, "RECEIVING", SPA)
    closing = g.exit(at(5), 14950)  # kg received, against the SPA's 15 000
    assert CloseVisit(UNLOADED, 14950, ()) in closing and state(g) is State.OPENING
    g.opened(at(5.1), UNLOADED.id)

    assert state(g) is State.PASSING
    assert EndAttempt("PASSED", ()) in g.leave(at(15))


@pytest.mark.parametrize(
    "truck", [replace(SKID, blocked=True), replace(SKID, company_inactive=True)]
)
def test_a_truck_barred_while_inside_may_still_leave(truck: VehicleRef) -> None:
    g = lane()
    identified(g, truck)

    assert (state(g), g.hold) == (State.VISIT_CHECK, None)


def test_an_agent_truck_with_the_los_count_leaves() -> None:
    g = lane()
    identified(g, TRUCK)
    g.visit_found(at(1), FILLED)

    assert CloseVisit(FILLED, 560, ()) in g.exit(at(5), 560)


@pytest.mark.parametrize("enforcement", ["block", "warn"])
def test_a_count_off_the_lo_holds_and_can_be_allowed(enforcement: str) -> None:
    g = lane(enforcement)
    identified(g, TRUCK)
    g.visit_found(at(1), FILLED)

    g.exit(at(5), 550)
    assert (state(g), g.hold) == (State.HOLD, "QTY_MISMATCH")
    allowed = g.override(at(9), "allow", "10 tabung rusak ditukar di sini")

    assert CloseVisit(FILLED, 550, ("QTY_MISMATCH", "OVERRIDE")) in allowed


@pytest.mark.parametrize(
    ("visit", "code"),
    [
        (VisitRef(UNLOADED.id, "RECEIVING", SPA, False, False), "UNLOADING_INCOMPLETE"),
        (VisitRef(FILLED.id, "DISPATCH", LO, False, False), "QC_MISSING"),
    ],
)
@pytest.mark.parametrize("enforcement", ["block", "warn"])
def test_what_is_missing_inside_holds_the_vehicle_until_it_is_recorded(
    visit: VisitRef, code: str, enforcement: str
) -> None:
    g = lane(enforcement)
    identified(g, SKID if visit.flow == "RECEIVING" else TRUCK)

    g.visit_found(at(1), visit)
    assert (state(g), g.hold) == (State.HOLD, code)
    again = g.recheck(at(60))  # recorded meanwhile on the Proses page

    assert any(isinstance(e, LoadVisit) for e in again) and state(g) is State.VISIT_CHECK
    g.visit_found(at(61), UNLOADED if visit.flow == "RECEIVING" else FILLED)
    assert state(g) is State.EXIT_CHECK


def test_no_open_visit_holds_and_an_allow_lets_it_out_without_closing_one() -> None:
    g = lane()
    identified(g)

    g.visit_found(at(1), None)
    assert (state(g), g.hold) == (State.HOLD, "NO_OPEN_VISIT")
    allowed = g.override(at(9), "allow", "masuk saat sistem mati")

    assert CloseVisit(None, None, ("NO_OPEN_VISIT", "OVERRIDE")) in allowed


def test_the_amount_is_only_taken_at_the_exit_check() -> None:
    g = lane()

    assert g.exit(at(0), 560) == [] and state(g) is State.IDLE


def test_a_skid_tank_without_a_measured_amount_is_received_as_its_spa_says() -> None:
    g = lane()
    identified(g)
    g.visit_found(at(1), UNLOADED)

    assert CloseVisit(UNLOADED, 15000, ()) in g.exit(at(5), None)


LO_NO_QTY = DocRef(uuid.uuid4(), "LO", "LO-2026-000789", 0, "CYL")  # "tanpa jumlah"
SPA_NO_QTY = DocRef(uuid.uuid4(), "SPA", "SPA-2026-000789", 0, "KG")


def test_an_lo_without_a_quantity_takes_any_count_without_a_mismatch() -> None:
    g = lane()
    identified(g, TRUCK)
    filled = VisitRef(FILLED.id, "DISPATCH", LO_NO_QTY, unloading_done=False, qc_done=True)
    g.visit_found(at(1), filled)

    assert CloseVisit(filled, 550, ()) in g.exit(at(5), 550)
    assert g.hold is None


def test_a_skid_tank_on_an_spa_without_a_quantity_records_no_amount_of_its_own() -> None:
    g = lane()
    identified(g)
    unloaded = VisitRef(UNLOADED.id, "RECEIVING", SPA_NO_QTY, unloading_done=True, qc_done=False)
    g.visit_found(at(1), unloaded)

    assert CloseVisit(unloaded, None, ()) in g.exit(at(5), None)  # never a GR of 0 kg


def test_a_transaction_against_a_document_without_a_quantity_has_no_variance() -> None:
    no_qty = VisitRef(FILLED.id, "DISPATCH", LO_NO_QTY, unloading_done=False, qc_done=True)

    tx = _transaction(no_qty, 550)
    assert tx.qty == 550 and tx.qty_document is None and tx.variance is None
    assert _transaction(FILLED, 550).variance == -10


def test_a_miscount_can_be_counted_again() -> None:
    g = lane()
    identified(g, TRUCK)
    g.visit_found(at(1), FILLED)
    g.exit(at(5), 550)

    g.recheck(at(9))  # the gate keeper typed it wrong: back to the exit check
    assert (state(g), g.hold) == (State.EXIT_CHECK, None)
    assert CloseVisit(FILLED, 560, ()) in g.exit(at(12), 560)


def test_a_vehicle_blocked_while_inside_can_still_leave() -> None:
    g = lane()
    blocked = VehicleRef(SKID.id, SKID.plate, SKID.type, blocked=True, kir_expired=True)

    assert LoadVisit(blocked) in identified(g, blocked) and state(g) is State.VISIT_CHECK


def test_with_the_exit_check_off_a_visit_closes_without_readings_or_amount() -> None:
    g = LaneOut(Rules("block", False, 6, 300, 15, exit_check=False))
    identified(g)
    bare = VisitRef(uuid.uuid4(), "RECEIVING", None, unloading_done=False, qc_done=False)

    assert CloseVisit(bare, None, ()) in g.visit_found(at(1), bare)
    assert state(g) is State.OPENING and g.hold is None


# --- exit_plate_check (migration 0018): off, the tag alone ------------------------------------

TAG_ONLY = Rules("block", False, 6, 300, 15, exit_check=False, exit_plate_check=False)


def said(effects: Sequence[object]) -> list[str]:
    return [e.clip for e in effects if isinstance(e, Say)]


def test_with_the_plate_check_off_the_tag_alone_decides_at_once() -> None:
    g = LaneOut(TAG_ONLY)
    g.arrive(at(0))
    out = g.rfid(at(0.3), "E28011700000020A1B2C3D01", SKID)

    assert LoadVisit(SKID) in out and state(g) is State.VISIT_CHECK  # no wait for the plate
    assert said(out) == ["rfid_valid"]  # nothing said about the plate
    assert g.plate(at(0.8), "D 8123 ABC", TRUCK) == []  # a later plate is not looked at
    assert (g.vehicle, g.flags) == (SKID, [])


def test_with_the_plate_check_off_another_vehicles_plate_is_no_mismatch() -> None:
    g = LaneOut(TAG_ONLY)
    g.arrive(at(0))
    g.plate(at(0.1), TRUCK.plate, TRUCK)  # the plate first: no decision yet
    assert state(g) is State.IDENTIFYING

    g.rfid(at(0.3), "E28011700000020A1B2C3D01", SKID)
    assert (state(g), g.vehicle, g.hold) == (State.VISIT_CHECK, SKID, None)


@pytest.mark.parametrize("enforcement", ["block", "warn"])
def test_with_the_plate_check_off_no_tag_is_held_even_in_warn_mode(enforcement: str) -> None:
    g = LaneOut(replace(TAG_ONLY, enforcement=enforcement))
    g.arrive(at(0))
    g.plate(at(0.5), SKID.plate, SKID)
    out = g.tick(at(6))

    assert (state(g), g.hold, g.vehicle) == (State.HOLD, "RFID_MISSING", SKID)
    assert said(out) == ["rfid_tidak_valid"]
    assert LoadVisit(SKID) in g.override(at(9), "allow", "stiker RFID rusak")  # with a reason
    assert g.flags == ["RFID_MISSING", "OVERRIDE"]


def test_with_the_plate_check_off_a_late_tag_ends_the_hold() -> None:
    g = LaneOut(TAG_ONLY)
    g.arrive(at(0))
    g.plate(at(0.5), SKID.plate, SKID)
    g.tick(at(6))
    g.rfid(at(8), "E28011700000020A1B2C3D01", SKID)

    assert (state(g), g.hold) == (State.VISIT_CHECK, None)


def test_with_the_plate_check_off_nothing_known_cannot_be_allowed() -> None:
    g = LaneOut(TAG_ONLY)
    g.arrive(at(0))
    g.rfid(at(0.3), "E2801170000002FFFFFFFFFF", None)  # a tag of no vehicle
    out = g.tick(at(6))

    assert (state(g), g.hold, g.resume) == (State.HOLD, "VEHICLE_UNKNOWN", None)
    assert said(out) == ["rfid_tidak_valid"]


def test_with_the_plate_check_on_the_plate_is_still_compared() -> None:
    g = LaneOut(replace(TAG_ONLY, exit_plate_check=True))
    g.arrive(at(0))
    g.rfid(at(0.3), "E28011700000020A1B2C3D01", SKID)
    assert state(g) is State.IDENTIFYING  # waits for the plate

    out = g.plate(at(0.8), SKID.plate, SKID)
    assert said(out) == ["rfid_valid", "plat_valid"] and state(g) is State.VISIT_CHECK

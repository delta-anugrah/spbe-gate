"""SOP-OPS-002 gate flow (bpt spec 2026-12-17-alur-gate-sop-design.md): the facility wait, the
substitute crew, the owner vehicle, gate out on BAST / verification / count / GI, and the visit
checklist the tablet draws from all that."""

import uuid
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from typing import Any

from spbe_edge.orchestrator.checklist import Row, rows
from spbe_edge.orchestrator.lane_in import (
    CREW_SUBSTITUTE,
    FACILITY_WAIT,
    CheckFace,
    CloseVisit,
    CrewRef,
    DocRef,
    LaneIn,
    OpenGate,
    Rules,
    State,
    VehicleRef,
    VisitRef,
    VisitSop,
)
from spbe_edge.orchestrator.lane_out import LaneOut

T0 = datetime(2026, 12, 17, 9, 0, tzinfo=UTC)
SKID = VehicleRef(uuid.uuid4(), "B 9123 KXA", "SKID_TANK")
TRUCK = VehicleRef(uuid.uuid4(), "D 8123 ABC", "AGENT_TRUCK")
OWNER = VehicleRef(uuid.uuid4(), "D 1 SPB", "OWNER")
SPA = DocRef(uuid.uuid4(), "SPA", "SPA-1", 15000, "KG", vehicle_id=SKID.id)
LO = DocRef(uuid.uuid4(), "LO", "LO-1", 560, "CYL")
AMT = CrewRef(uuid.uuid4(), "AMT-001", "Budi")
SOP = Rules("block", True, 6, 300, 15, doc_check=False, cargo_check=False, exit_check=False)
ON = replace(SOP, manager_hold=True, facility_check=True, crew_check=True, sop_exit=True)


def at(s: float) -> datetime:
    return T0 + timedelta(seconds=s)


def state(g: LaneIn) -> State:  # read through a call: mypy keeps no narrowing across events
    return g.state


def identified(g: LaneIn, v: VehicleRef) -> list[Any]:
    g.arrive(at(0))
    g.rfid(at(0.3), "E28011700000020A1B2C3D01", v)
    out = list(g.plate(at(0.8), v.plate, v))
    if not isinstance(g, LaneOut):
        out += g.documents(at(0.9))  # the controller's LoadDocuments: the doc check is off
    return out


def marks(g: LaneIn) -> list[tuple[str, str]]:
    return [(r.key, r.mark) for r in rows(g)]


def test_a_skid_tank_waits_for_the_facility_then_goes_on() -> None:
    g = LaneIn(ON)
    g.facility_ready = False
    identified(g, SKID)
    g.face(at(1), "MATCH", AMT)
    g.checklist(at(2), apd_ok=True, seal_ok=None, qty_ok=None)

    assert (state(g), g.hold) == (State.HOLD, FACILITY_WAIT)
    assert ("facility", "wait") in marks(g)  # a wait, not a failure
    effects = g.facility(at(3), ready=True)
    assert state(g) is State.OPENING and any(isinstance(e, OpenGate) for e in effects)


def test_the_facility_row_ticks_as_soon_as_the_manager_says_so() -> None:
    g = LaneIn(ON)
    g.facility_ready = False
    identified(g, SKID)
    g.face(at(1), "MATCH", AMT)
    assert ("facility", "wait") in marks(g)

    g.facility(at(2), ready=True)  # still at the checklist: the row ticks now, not at the barrier
    assert state(g) is State.CHECKLIST and ("facility", "ok") in marks(g)
    g.facility(at(3), ready=False)
    assert ("facility", "wait") in marks(g)


def test_the_facility_switch_is_not_asked_of_an_agent_truck_or_when_off() -> None:
    for rules, vehicle in ((ON, TRUCK), (SOP, SKID)):
        g = LaneIn(rules)
        g.facility_ready = False
        identified(g, vehicle)
        g.face(at(1), "MATCH", AMT)
        g.checklist(at(2), apd_ok=True, seal_ok=None, qty_ok=None)
        assert state(g) is State.OPENING


def test_a_substitute_crew_is_named_only_with_the_crew_check_and_never_let_in() -> None:
    held = LaneIn(ON)
    identified(held, SKID)
    held.face(at(1), "MATCH", AMT, substitute=True)
    assert (state(held), held.hold, held.crew) == (State.HOLD, CREW_SUBSTITUTE, AMT)
    assert ("face", "fail") in marks(held)

    unnamed = LaneIn(SOP)
    identified(unnamed, SKID)
    unnamed.face(at(1), "MATCH", AMT, substitute=True)
    assert (state(unnamed), unnamed.hold, unnamed.crew) == (State.HOLD, "FACE_MISMATCH", None)
    assert unnamed.face_result is not None and unnamed.face_result.reason == "NO_MATCH"


def test_a_substitute_crew_with_an_expired_licence_is_held_as_a_substitute() -> None:
    held = LaneIn(ON)
    identified(held, SKID)
    held.face(at(1), "MATCH", replace(AMT, license_expired=True), substitute=True)
    assert (state(held), held.hold) == (State.HOLD, CREW_SUBSTITUTE)


def test_an_allowed_hold_shows_the_approver_on_its_row() -> None:
    g = LaneIn(ON)
    identified(g, SKID)
    g.face(at(1), "MATCH", AMT, substitute=True)
    g.approvers[CREW_SUBSTITUTE] = "SPV-001 Siti"
    g.override(at(2), "allow", "AMT pengganti, sudah dicek manager")

    assert Row("face", "override", "SPV-001 Siti") in rows(g)
    assert state(g) is State.CHECKLIST


def test_an_owner_vehicle_skips_only_the_document() -> None:
    g = LaneIn(replace(ON, doc_check=True, cargo_check=True))
    effects = identified(g, OWNER)
    assert state(g) is State.FACE_CHECK and g.flow == "OWNER"
    assert any(isinstance(e, CheckFace) for e in effects)
    assert [k for k, _ in marks(g)] == ["identity", "face", "checklist", "barrier"]

    g.face(at(1), "MATCH", AMT)
    assert state(g) is State.CHECKLIST and not g.cargo_asked()  # APD only: no document to count
    effects = g.checklist(at(2), apd_ok=True, seal_ok=None, qty_ok=None)
    assert any(isinstance(e, OpenGate) and e.flow == "OWNER" and e.crew == AMT for e in effects)


def test_an_owner_vehicle_past_its_kir_is_held() -> None:
    g = LaneIn(replace(ON, doc_check=True, kir_check=True))
    identified(g, replace(OWNER, kir_expired=True))
    assert (state(g), g.hold) == (State.HOLD, "KIR_EXPIRED")

    g.override(at(2), "allow", "KIR sedang diperpanjang")
    g.documents(at(2))  # the controller's LoadDocuments
    assert state(g) is State.FACE_CHECK and "KIR_EXPIRED" in g.flags


def test_an_owner_vehicle_with_an_unknown_face_is_held() -> None:
    g = LaneIn(ON)
    identified(g, OWNER)
    g.face(at(1), "NO_CANDIDATES", None)
    assert (state(g), g.hold) == (State.HOLD, "NO_ENROLLED_CREW")


def test_an_owner_vehicle_with_the_face_check_off_goes_to_the_checklist() -> None:
    g = LaneIn(replace(ON, face_required=False))
    identified(g, OWNER)
    assert state(g) is State.CHECKLIST


def test_a_typed_plate_is_a_manual_identity() -> None:
    g = LaneIn(SOP)
    identified(g, SKID)
    g.typed_by = "GK-001 Marco Abel"
    assert rows(g)[0] == Row("identity", "manual", "GK-001 Marco Abel")


def out_lane() -> LaneOut:
    return LaneOut(ON)


def visit(flow: str, doc: DocRef | None, sop: VisitSop) -> VisitRef:
    return VisitRef(uuid.uuid4(), flow, doc, unloading_done=False, qc_done=False, sop=sop)


def test_a_skid_tank_waits_at_gate_out_for_its_bast() -> None:
    g = out_lane()
    identified(g, SKID)
    v = visit("RECEIVING", SPA, VisitSop())
    g.visit_found(at(1), v)
    assert state(g) is State.EXIT_CHECK and ("bast", "wait") in marks(g)

    done = replace(v, sop=VisitSop(bast_by="ADM-001 Rina", bast_manual=True))
    effects = g.refresh(at(5), done)
    assert state(g) is State.OPENING
    assert CloseVisit(done, None, ()) in effects  # no transaction: the GR is the cloud's
    assert Row("bast", "manual", "ADM-001 Rina") in rows(g)


def test_an_agent_truck_needs_verification_count_and_gi_in_that_order() -> None:
    g = out_lane()
    identified(g, TRUCK)
    v = visit("DISPATCH", LO, VisitSop())
    g.visit_found(at(1), v)
    assert g.sop_missing() == ["VERIFY", "COUNT", "GI"]

    verified = replace(v, sop=VisitSop(verified_by="KR-001 Joko"))
    g.refresh(at(2), verified)
    g.exit(at(3), 560)
    assert state(g) is State.EXIT_CHECK and g.sop_missing() == ["GI"]
    assert marks(g)[2:] == [("verify", "ok"), ("count", "ok"), ("gi", "wait"), ("barrier", "wait")]

    queued = replace(v, sop=VisitSop(verified_by="KR-001 Joko", gi_queued_by="GK-001 Marco"))
    g.refresh(at(4), queued)
    assert state(g) is State.OPENING and Row("gi", "manual", "GK-001 Marco") in rows(g)


def test_a_wrong_count_holds_until_the_manager_allows_it() -> None:
    g = out_lane()
    identified(g, TRUCK)
    v = visit("DISPATCH", LO, VisitSop(verified_by="KR-001 Joko"))
    g.visit_found(at(1), v)
    g.exit(at(2), 550)

    assert (state(g), g.hold) == (State.HOLD, "QTY_MISMATCH") and ("count", "fail") in marks(g)
    g.approvers["QTY_MISMATCH"] = "SPV-001 Siti"
    g.override(at(3), "allow", "Kurang 10 tabung, LO direvisi")
    assert state(g) is State.EXIT_CHECK and g.sop_missing() == ["GI"]
    assert Row("count", "override", "SPV-001 Siti") in rows(g)


def test_an_owner_vehicle_leaves_on_its_open_visit() -> None:
    g = out_lane()
    identified(g, OWNER)
    g.visit_found(at(1), visit("OWNER", None, VisitSop()))
    assert state(g) is State.OPENING
    assert [k for k, _ in marks(g)] == ["identity", "visit", "barrier"]


def test_an_idle_lane_has_no_checklist() -> None:
    assert rows(LaneIn(ON)) == []

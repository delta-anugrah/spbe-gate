"""Lane IN decisions (SPEC-EDGE §4.1), driven event by event: no DB, no devices, no real clock."""

import uuid
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

from spbe_edge.orchestrator.lane_in import (
    FACE_GRACE_S,
    SPELL,
    CheckFace,
    CrewRef,
    DocRef,
    Effect,
    EndAttempt,
    LaneIn,
    LoadDocuments,
    OpenGate,
    Rules,
    Say,
    State,
    Transition,
    TypedDoc,
    VehicleRef,
)

T0 = datetime(2026, 11, 4, 3, 0, tzinfo=UTC)
TRANSPORTER, AGENT = uuid.uuid4(), uuid.uuid4()
SKID = VehicleRef(uuid.uuid4(), "B 9123 KXA", "SKID_TANK", company_id=TRANSPORTER)
TRUCK = VehicleRef(uuid.uuid4(), "D 8123 ABC", "AGENT_TRUCK", company_id=AGENT)
FROM, TO = T0 - timedelta(days=1), T0 + timedelta(days=1)
SPA = DocRef(uuid.uuid4(), "SPA", "SPA-2026-000123", 15000, "KG", "OPEN", FROM, TO, SKID.id)
LO = DocRef(uuid.uuid4(), "LO", "LO-2026-000456", 560, "CYL", "OPEN", FROM, TO, None, AGENT)
AMT = CrewRef(uuid.uuid4(), "AMT-001", "Budi Santoso")
DRIVER = CrewRef(uuid.uuid4(), "DRV-001", "Slamet Riyadi")


def lane(enforcement: str = "block", face_required: bool = True) -> LaneIn:
    return LaneIn(Rules(enforcement, face_required, identify_s=6, checklist_s=300, face_s=15))


def at(s: float) -> datetime:
    return T0 + timedelta(seconds=s)


def state(g: LaneIn) -> State:  # read through a call: mypy keeps no narrowing across events
    return g.state


def identified(g: LaneIn, vehicle: VehicleRef = SKID) -> None:
    g.arrive(at(0))
    g.rfid(at(0.3), "E28011700000020A1B2C3D01", vehicle)
    g.plate(at(0.8), vehicle.plate, vehicle)


def at_face_check(g: LaneIn, vehicle: VehicleRef = SKID, doc: DocRef = SPA) -> None:
    identified(g, vehicle)
    g.documents(at(1))
    g.number(at(1), doc)


def test_a_skid_tank_with_its_spa_and_amt_passes_the_gate() -> None:
    g = lane()

    assert g.arrive(at(0)) == [Transition(State.IDLE, State.IDENTIFYING, None)]
    g.rfid(at(0.3), "E28011700000020A1B2C3D01", SKID)
    agreed = g.plate(at(0.8), "B 9123 KXA", SKID)  # tag and plate agree: no wait for the timer
    assert state(g) is State.DOC_CHECK and LoadDocuments(SKID) in agreed
    assert g.documents(at(0.9)) == [] and state(g) is State.DOC_CHECK  # waits for the number
    assert CheckFace(SKID) in g.number(at(0.9), SPA) and state(g) is State.FACE_CHECK
    g.face(at(2), "MATCH", AMT)
    assert (g.state, g.flow, g.crew) == (State.CHECKLIST, "RECEIVING", AMT)
    opening = g.checklist(at(10), apd_ok=True, seal_ok=True, qty_ok=None)
    assert OpenGate("RECEIVING", SKID, SPA, AMT, ()) in opening and state(g) is State.OPENING
    g.opened(at(10.1), uuid.uuid4())
    assert state(g) is State.PASSING
    assert EndAttempt("PASSED", ()) in g.leave(at(20))
    assert (g.state, g.vehicle) == (State.IDLE, None)  # ready for the next vehicle


def test_no_face_answer_within_face_s_and_its_grace_is_a_face_timeout() -> None:
    g = lane(enforcement="block")
    at_face_check(g)  # since 1 s

    early = g.tick(at(1 + 15 + FACE_GRACE_S - 0.1))
    g.tick(at(1 + 15 + FACE_GRACE_S))

    assert early == [] and (g.state, g.hold) == (State.HOLD, "FACE_TIMEOUT")


def test_a_face_answer_after_face_s_but_within_the_grace_keeps_its_reason() -> None:
    g = lane(enforcement="block")
    at_face_check(g)  # since 1 s

    g.tick(at(16.5))  # past face_s: the service's own deadline started later
    g.face(at(16.8), "NOT_LIVE", None, 0.4, 0.2, hint="DARK")

    assert (g.state, g.hold) == (State.HOLD, "LIVENESS_FAIL")
    assert g.face_result is not None and g.face_result.hint == "DARK"


def test_an_agent_truck_needs_its_lo_and_the_cylinder_count_of_the_lo() -> None:
    g = lane()
    at_face_check(g, TRUCK, LO)
    g.face(at(2), "MATCH", DRIVER)

    g.checklist(at(10), apd_ok=True, seal_ok=None, qty_ok=False)  # cylinders don't match the LO

    assert (g.state, g.flow) == (State.REJECTED, "DISPATCH")
    assert EndAttempt("REJECTED", ()) in g.leave(at(20))


def test_an_lo_without_a_quantity_skips_the_cylinder_count() -> None:
    g = lane()
    at_face_check(g, TRUCK, replace(LO, qty=0))
    g.face(at(2), "MATCH", DRIVER)

    assert not g.cargo_asked()  # nothing to count against
    opening = g.checklist(at(10), apd_ok=True, seal_ok=None, qty_ok=None)

    assert state(g) is State.OPENING and any(isinstance(e, OpenGate) for e in opening)


def test_an_lo_with_a_quantity_still_asks_the_cylinder_count() -> None:
    g = lane()
    at_face_check(g, TRUCK, LO)
    g.face(at(2), "MATCH", DRIVER)

    assert g.cargo_asked()
    g.checklist(at(10), apd_ok=True, seal_ok=None, qty_ok=None)

    assert state(g) is State.REJECTED


def test_without_its_plate_the_tag_alone_identifies_after_identify_s() -> None:
    g = lane()
    g.arrive(at(0))
    g.rfid(at(0.3), "E28011700000020A1B2C3D01", SKID)

    assert g.tick(at(5.9)) == [] and state(g) is State.IDENTIFYING
    g.tick(at(6))

    assert (g.state, g.vehicle, g.flags) == (State.DOC_CHECK, SKID, ["ANPR_MISS"])


@pytest.mark.parametrize(
    ("rfid", "plate", "code", "vehicle"),
    [
        (None, SKID, "RFID_MISSING", SKID),  # plate only
        (SKID, TRUCK, "PLATE_RFID_MISMATCH", SKID),  # the tag is the stronger evidence
    ],
)
@pytest.mark.parametrize("enforcement", ["block", "warn"])
def test_an_identity_doubt_holds_in_block_mode_and_is_a_flag_in_warn_mode(
    rfid: VehicleRef | None,
    plate: VehicleRef,
    code: str,
    vehicle: VehicleRef,
    enforcement: str,
) -> None:
    g = lane(enforcement)
    g.arrive(at(0))
    if rfid is not None:
        g.rfid(at(0.3), "E28011700000020A1B2C3D01", rfid)
    g.plate(at(0.8), plate.plate, plate)

    g.tick(at(6))

    if enforcement == "block":
        assert (g.state, g.hold) == (State.HOLD, code)
    else:
        assert (g.state, g.vehicle, g.flags) == (State.DOC_CHECK, vehicle, [code])


def test_with_the_tag_switch_on_a_swapped_tag_holds_even_in_warn_mode() -> None:
    g = LaneIn(Rules("warn", True, 6, 300, 15, tag_check=True))
    g.arrive(at(0))
    g.rfid(at(0.3), "E28011700000020A1B2C3D01", SKID)
    g.plate(at(0.8), TRUCK.plate, TRUCK)
    g.tick(at(6))

    assert (state(g), g.hold) == (State.HOLD, "PLATE_RFID_MISMATCH")
    g.override(at(9), "allow", "tag ditukar bengkel, surat ada")
    assert (state(g), g.vehicle, g.flags) == (
        State.DOC_CHECK,
        SKID,
        ["PLATE_RFID_MISMATCH", "OVERRIDE"],
    )


def test_the_tag_switch_leaves_a_missing_tag_a_flag_in_warn_mode() -> None:
    g = LaneIn(Rules("warn", True, 6, 300, 15, tag_check=True))
    g.arrive(at(0))
    g.plate(at(0.8), SKID.plate, SKID)
    g.tick(at(6))

    assert (state(g), g.flags) == (State.DOC_CHECK, ["RFID_MISSING"])


@pytest.mark.parametrize("enforcement", ["block", "warn"])
def test_an_unknown_vehicle_holds_even_in_warn_mode_and_cannot_be_allowed(
    enforcement: str,
) -> None:
    g = lane(enforcement)
    g.arrive(at(0))
    g.rfid(at(0.3), "E2800000DEADBEEF", None)  # a tag nobody registered

    g.tick(at(6))

    assert (g.state, g.hold) == (State.HOLD, "VEHICLE_UNKNOWN")
    with pytest.raises(ValueError, match="NOTHING_TO_ALLOW"):
        g.override(at(7), "allow", "sopir bilang kendaraan baru")


def test_the_gate_keeper_types_the_plate_of_an_unknown_vehicle() -> None:
    g = lane("warn")
    g.arrive(at(0))
    g.tick(at(6))  # no tag, no plate

    g.plate(at(9), "B 9123 KXA", SKID)  # typed on the tablet

    assert (g.state, g.vehicle, g.flags) == (State.DOC_CHECK, SKID, ["RFID_MISSING"])


@pytest.mark.parametrize("enforcement", ["block", "warn"])
def test_no_document_holds_even_in_warn_mode_and_an_allow_goes_on_without_one(
    enforcement: str,
) -> None:
    g = lane(enforcement)
    identified(g)

    g.documents(at(1))
    g.number(at(1), None)
    assert (g.state, g.hold) == (State.HOLD, "DOC_NOT_FOUND")
    allowed = g.override(at(5), "allow", "SPA menyusul dari kantor")

    assert CheckFace(SKID) in allowed and state(g) is State.FACE_CHECK
    assert (g.document, g.flags) == (None, ["DOC_NOT_FOUND", "OVERRIDE"])


A_LO_OF_OTHERS = replace(LO, company_id=uuid.uuid4())
A_SPA_OF_OTHERS = replace(SPA, vehicle_id=uuid.uuid4())


@pytest.mark.parametrize(
    ("vehicle", "doc", "code"),
    [
        (SKID, None, "DOC_NOT_FOUND"),
        (SKID, replace(SPA, conflict=True), "DOC_CONFLICT"),
        (SKID, replace(SPA, conflict=True, status="CANCELLED"), "DOC_CONFLICT"),
        (SKID, replace(SPA, status="CANCELLED"), "DOC_CANCELLED"),
        (SKID, replace(SPA, status="IN_USE"), "DOC_USED"),
        (TRUCK, replace(LO, status="CONSUMED"), "DOC_USED"),  # 1 LO = 1 truck = 1 trip
        (SKID, replace(SPA, valid_from=T0 + timedelta(hours=1)), "DOC_NOT_YET"),
        (SKID, replace(SPA, valid_to=T0 - timedelta(hours=1)), "DOC_EXPIRED"),
        (SKID, LO, "DOC_WRONG_TYPE"),  # an LO for a skid tank
        (TRUCK, SPA, "DOC_WRONG_TYPE"),  # an SPA for an agent truck
        (SKID, A_SPA_OF_OTHERS, "DOC_WRONG_VEHICLE"),
        (TRUCK, A_LO_OF_OTHERS, "DOC_WRONG_COMPANY"),
        # the first problem in the order wins: cancelled and expired and for another vehicle
        (SKID, replace(A_SPA_OF_OTHERS, status="CANCELLED", valid_to=FROM), "DOC_CANCELLED"),
        (SKID, replace(A_SPA_OF_OTHERS, valid_to=FROM), "DOC_EXPIRED"),
    ],
)
@pytest.mark.parametrize("enforcement", ["block", "warn"])
def test_a_typed_number_that_does_not_fit_holds_even_in_warn_mode(
    vehicle: VehicleRef, doc: DocRef | None, code: str, enforcement: str
) -> None:
    g = lane(enforcement)
    identified(g, vehicle)
    g.documents(at(1))

    g.number(at(2), doc)

    assert (g.state, g.hold, g.document) == (State.HOLD, code, None)
    assert g.resume is State.FACE_CHECK  # the gate keeper may allow it, with a reason


def test_a_good_number_binds_the_document_for_either_vehicle() -> None:
    for vehicle, doc in ((SKID, SPA), (TRUCK, LO)):
        g = lane()
        identified(g, vehicle)
        g.documents(at(1))

        g.number(at(2), doc)

        assert (g.state, g.document, g.hold, g.flags) == (State.FACE_CHECK, doc, None, [])


def test_a_number_is_only_taken_at_doc_check_or_on_a_doc_hold() -> None:
    g = lane()
    assert g.number(at(0), SPA) == []  # idle
    identified(g, OLD_KIR)
    g.documents(at(1))
    assert g.number(at(2), SPA) == [] and g.hold == "KIR_EXPIRED"  # another kind of hold
    g2 = lane()
    identified(g2)
    g2.documents(at(1))
    g2.number(at(2), SPA)
    assert g2.number(at(3), LO) == [] and state(g2) is State.FACE_CHECK  # past the check


def test_a_typo_is_typed_again_from_the_hold() -> None:
    g = lane()
    identified(g)
    g.documents(at(1))
    g.number(at(2), None)
    assert (g.state, g.hold) == (State.HOLD, "DOC_NOT_FOUND")

    g.number(at(3), replace(SPA, vehicle_id=uuid.uuid4()))  # a wrong one again: a new hold
    assert (g.state, g.hold, g.resume) == (State.HOLD, "DOC_WRONG_VEHICLE", State.FACE_CHECK)
    again = g.number(at(4), SPA)

    assert CheckFace(SKID) in again
    assert (g.state, g.hold, g.document, g.flags) == (State.FACE_CHECK, None, SPA, [])


def test_a_failed_typed_number_is_shown_but_never_bound() -> None:
    g = lane(face_required=False)
    identified(g)
    g.documents(at(1))
    g.number(at(2), None, ("SPA", "SPA-2026-999"))  # DOC_NOT_FOUND: only what was typed
    assert g.typed_document == TypedDoc("SPA", "SPA-2026-999", "DOC_NOT_FOUND")
    g.number(at(3), replace(SPA, status="IN_USE"))  # without `typed`: the document's own
    assert g.typed_document == TypedDoc("SPA", SPA.number, "DOC_USED")

    g.override(at(4), "allow", "SPA dipakai truk lain, dicek kantor")
    opening = g.checklist(at(5), apd_ok=True, seal_ok=True, qty_ok=None)

    assert OpenGate("RECEIVING", SKID, None, None, ("DOC_USED", "OVERRIDE")) in opening
    assert (g.document, g.typed_document) == (None, TypedDoc("SPA", SPA.number, "DOC_USED"))
    g.leave(at(9))
    assert g.typed_document is None  # reset with the attempt

    g2 = lane()
    identified(g2)
    g2.documents(at(1))
    g2.number(at(2), None, ("SPA", "SPA-TYPO"))
    g2.number(at(3), SPA, ("SPA", SPA.number))  # retyped right: bound, the failed one gone
    assert (g2.document, g2.typed_document) == (SPA, None)


def test_a_document_taken_meanwhile_holds_the_gate_and_can_be_retyped() -> None:
    g = lane(face_required=False)
    identified(g)
    g.documents(at(1))
    g.number(at(1), SPA)
    opening = g.checklist(at(5), apd_ok=True, seal_ok=True, qty_ok=None)
    assert OpenGate("RECEIVING", SKID, SPA, None, ()) in opening

    assert g.recheck_document(at(5), SPA) == []  # still fine: nothing to do
    g.recheck_document(at(5), replace(SPA, status="IN_USE"))
    assert (g.state, g.hold, g.document, g.resume) == (State.HOLD, "DOC_USED", None, State.OPENING)
    assert g.typed_document == TypedDoc("SPA", SPA.number, "DOC_USED")  # unbound, still shown
    other = replace(SPA, id=uuid.uuid4(), number="SPA-2026-000999")
    retyped = g.number(at(6), other)  # another SPA of its own goes straight to the gate

    assert OpenGate("RECEIVING", SKID, other, None, ()) in retyped and state(g) is State.OPENING
    g.recheck_document(at(6), replace(other, status="IN_USE"))
    allowed = g.override(at(7), "allow", "SPA diperiksa di kantor")
    assert OpenGate("RECEIVING", SKID, None, None, ("DOC_USED", "OVERRIDE")) in allowed


@pytest.mark.parametrize(
    ("fresh", "code"),
    [
        (replace(SPA, status="CANCELLED"), "DOC_CANCELLED"),  # the cloud cancelled it meanwhile
        (replace(SPA, valid_to=T0 - timedelta(minutes=1)), "DOC_EXPIRED"),  # a long checklist
        (replace(SPA, status="CONSUMED"), "DOC_USED"),
        (replace(SPA, conflict=True), "DOC_CONFLICT"),
        (None, "DOC_NOT_FOUND"),  # deleted
    ],
)
def test_a_document_that_went_bad_before_the_gate_opens_holds_on_what_is_wrong(
    fresh: DocRef | None, code: str
) -> None:
    g = lane(face_required=False)
    identified(g)
    g.documents(at(1))
    g.number(at(1), SPA)
    g.checklist(at(5), apd_ok=True, seal_ok=True, qty_ok=None)

    g.recheck_document(at(5), fresh)

    assert (g.state, g.hold, g.document, g.resume) == (State.HOLD, code, None, State.OPENING)


@pytest.mark.parametrize(
    ("reason", "code"),
    [
        ("NO_MATCH", "FACE_MISMATCH"),
        ("NOT_LIVE", "LIVENESS_FAIL"),
        ("TIMEOUT", "FACE_TIMEOUT"),
        ("NO_FACE", "FACE_TIMEOUT"),
        ("NO_CANDIDATES", "NO_ENROLLED_CREW"),
    ],
)
@pytest.mark.parametrize("enforcement", ["block", "warn"])
def test_a_face_problem_holds_in_block_mode_and_is_a_flag_in_warn_mode(
    reason: str, code: str, enforcement: str
) -> None:
    g = lane(enforcement)
    at_face_check(g)

    g.face(at(5), reason, None)

    if enforcement == "block":
        assert (g.state, g.hold) == (State.HOLD, code)
    else:
        assert (g.state, g.crew, g.flags) == (State.CHECKLIST, None, [code])


def test_the_gate_keeper_can_check_the_face_again() -> None:
    g = lane()
    at_face_check(g)
    g.face(at(5), "NO_MATCH", None)

    again = g.retry_face(at(8))

    assert CheckFace(SKID) in again and (g.state, g.hold) == (State.FACE_CHECK, None)


def test_without_a_face_camera_the_document_leads_to_the_checklist() -> None:
    g = lane(face_required=False)
    identified(g)

    g.documents(at(1))
    assert g.number(at(1), SPA) and state(g) is State.CHECKLIST


def test_a_rejected_hold_ends_the_attempt_rejected() -> None:
    g = lane()
    identified(g)
    g.documents(at(1))
    g.number(at(1), None)

    g.override(at(5), "reject", "SPA tidak ada, kembali ke depot")

    assert state(g) is State.REJECTED
    assert EndAttempt("REJECTED", ("DOC_NOT_FOUND",)) in g.leave(at(30))


def test_a_vehicle_backing_out_before_the_gate_opens_is_abandoned() -> None:
    g = lane()
    g.arrive(at(0))
    g.rfid(at(0.3), "E28011700000020A1B2C3D01", SKID)

    assert EndAttempt("ABANDONED", ()) in g.leave(at(2)) and state(g) is State.IDLE


def test_an_unanswered_checklist_holds_after_checklist_s_and_can_be_resumed() -> None:
    g = lane()
    at_face_check(g)
    g.face(at(2), "MATCH", AMT)

    g.tick(at(302))
    assert (g.state, g.hold) == (State.HOLD, "CHECKLIST_TIMEOUT")
    g.override(at(310), "allow", "gate keeper tadi ke toilet")

    assert state(g) is State.CHECKLIST and g.tick(at(311)) == []  # a fresh checklist_s


# --- what the registers say about the vehicle and its crew --------------------------------------

BLOCKED = VehicleRef(SKID.id, SKID.plate, SKID.type, blocked=True)
OLD_KIR = VehicleRef(SKID.id, SKID.plate, SKID.type, kir_expired=True)
NO_SIM = CrewRef(AMT.id, AMT.code, AMT.name, license_expired=True)


@pytest.mark.parametrize("enforcement", ["block", "warn"])
def test_a_blocked_vehicle_holds_and_cannot_be_allowed(enforcement: str) -> None:
    g = lane(enforcement)
    identified(g, BLOCKED)

    assert (state(g), g.hold, g.resume) == (State.HOLD, "VEHICLE_BLOCKED", None)
    with pytest.raises(ValueError, match="NOTHING_TO_ALLOW"):
        g.override(at(5), "allow", "sopir minta lewat saja")


@pytest.mark.parametrize("enforcement", ["block", "warn"])
def test_an_expired_kir_holds_until_the_gate_keeper_allows_it(enforcement: str) -> None:
    g = lane(enforcement)
    identified(g, OLD_KIR)
    held = g.documents(at(1))

    assert (state(g), g.hold) == (State.HOLD, "KIR_EXPIRED")
    assert not any(isinstance(e, CheckFace) for e in held)
    again = g.override(at(5), "allow", "KIR sedang diperpanjang, surat ada")
    assert LoadDocuments(OLD_KIR) in again  # the documents once more: now it waits for the number
    g.documents(at(6))
    g.number(at(7), SPA)
    assert (state(g), g.document, g.flags) == (State.FACE_CHECK, SPA, ["KIR_EXPIRED", "OVERRIDE"])


def test_with_the_kir_switch_off_an_expired_kir_goes_on() -> None:
    g = LaneIn(Rules("block", True, 6, 300, 15, kir_check=False))
    identified(g, OLD_KIR)
    g.documents(at(1))
    g.number(at(1), SPA)

    assert (state(g), g.hold, g.flags) == (State.FACE_CHECK, None, [])


@pytest.mark.parametrize("enforcement", ["block", "warn"])
def test_an_amt_with_an_expired_licence_holds_after_the_face_matches(enforcement: str) -> None:
    g = lane(enforcement)
    at_face_check(g)

    g.face(at(2), "MATCH", NO_SIM)
    assert (state(g), g.hold, g.crew) == (State.HOLD, "LICENSE_EXPIRED", NO_SIM)
    g.override(at(5), "allow", "SIM baru sudah diambil, fotokopi ada")
    assert state(g) is State.CHECKLIST


def test_the_gate_alone_needs_no_document_and_asks_only_apd() -> None:
    g = LaneIn(Rules("block", True, 6, 300, 15, doc_check=False, cargo_check=False))
    identified(g)

    assert CheckFace(SKID) in g.documents(at(1)) and g.hold is None  # no SPA: no HOLD
    assert g.number(at(1.5), SPA) == []  # a typed number means nothing with the check off
    g.face(at(2), "MATCH", AMT)
    opening = g.checklist(at(10), apd_ok=True, seal_ok=None, qty_ok=None)
    assert OpenGate("RECEIVING", SKID, None, AMT, ()) in opening and state(g) is State.OPENING


def test_without_apd_the_gate_alone_still_rejects() -> None:
    g = LaneIn(Rules("block", False, 6, 300, 15, doc_check=False, cargo_check=False))
    identified(g)
    g.documents(at(1))

    g.checklist(at(10), apd_ok=False, seal_ok=None, qty_ok=None)
    assert state(g) is State.REJECTED


# --- "Scan ulang Face ID" and "Baca plat lagi" (Abel 2026-12-17) --------------------------------

CREW_CHECK = Rules("block", True, 6, 300, 15, crew_check=True)


def step_clips(effects: list[Effect]) -> list[str]:
    """The clips said, the spelled plate (eja_*) left out."""
    return [e.clip for e in effects if isinstance(e, Say) and not e.clip.startswith(SPELL)]


@pytest.mark.parametrize(
    ("rules", "reason", "crew", "hold"),
    [
        (lane().rules, "NO_MATCH", None, "FACE_MISMATCH"),
        (lane().rules, "NO_CANDIDATES", None, "NO_ENROLLED_CREW"),
        (CREW_CHECK, "MATCH", AMT, "CREW_SUBSTITUTE"),
    ],
)
def test_a_face_hold_is_scanned_again_with_its_failure_forgotten(
    rules: Rules, reason: str, crew: CrewRef | None, hold: str
) -> None:
    g = LaneIn(rules)
    at_face_check(g)
    g.face(at(2), reason, crew, substitute=True)
    assert (state(g), g.hold, g.can_rescan_face()) == (State.HOLD, hold, True)

    again = g.retry_face(at(5))

    assert CheckFace(SKID) in again and Transition(State.HOLD, State.FACE_CHECK, "RETRY") in again
    assert (g.state, g.hold, g.resume, g.crew, g.face_result) == (
        State.FACE_CHECK,
        None,
        None,
        None,
        None,
    )


@pytest.mark.parametrize("reason", ["NO_MATCH", "NOT_LIVE", "TIMEOUT", "NO_CANDIDATES"])
def test_a_face_let_on_flagged_in_warn_mode_is_scanned_again_from_the_checklist(
    reason: str,
) -> None:
    g = lane("warn")
    at_face_check(g)
    g.face(at(2), reason, None)
    assert state(g) is State.CHECKLIST and g.can_rescan_face()

    again = g.retry_face(at(5))

    assert CheckFace(SKID) in again
    assert (g.state, g.crew, g.face_result, g.flags) == (State.FACE_CHECK, None, None, [])


def test_an_allowed_substitute_is_scanned_again_and_the_override_kept() -> None:
    g = LaneIn(CREW_CHECK)
    at_face_check(g)
    g.face(at(2), "MATCH", AMT, substitute=True)
    g.override(at(3), "allow", "AMT pengganti, dicek manager")
    assert (state(g), g.flags) == (State.CHECKLIST, ["CREW_SUBSTITUTE", "OVERRIDE"])

    g.retry_face(at(5))

    assert (g.state, g.crew, g.flags) == (State.FACE_CHECK, None, ["OVERRIDE"])


def test_no_rescan_from_an_expired_licence_or_a_clean_checklist() -> None:
    expired = lane()
    at_face_check(expired)
    expired.face(at(2), "MATCH", NO_SIM)
    clean = lane()
    at_face_check(clean)
    clean.face(at(2), "MATCH", AMT)

    assert (expired.hold, expired.can_rescan_face(), expired.retry_face(at(5))) == (
        "LICENSE_EXPIRED",
        False,
        [],
    )
    assert (state(clean), clean.can_rescan_face(), clean.retry_face(at(5))) == (
        State.CHECKLIST,
        False,
        [],
    )
    assert (state(expired), expired.crew, clean.crew) == (State.HOLD, NO_SIM, AMT)  # unchanged


def tag_only(g: LaneIn, step: State) -> None:
    """The lane gone on with the tag alone (ANPR_MISS), brought to `step`."""
    g.arrive(at(0))
    g.rfid(at(0.3), "E28011700000020A1B2C3D01", SKID)
    g.tick(at(6))
    if step is not State.DOC_CHECK:
        g.number(at(7), SPA)
    if step is State.CHECKLIST:
        g.face(at(8), "MATCH", AMT)
    assert (g.state, g.flags, g.rereads_plate()) == (step, ["ANPR_MISS"], True)


LATE_STEPS = [State.DOC_CHECK, State.FACE_CHECK, State.CHECKLIST]


@pytest.mark.parametrize("step", LATE_STEPS)
def test_a_late_read_of_the_trucks_own_plate_clears_anpr_miss_where_the_lane_stands(
    step: State,
) -> None:
    g = lane()
    tag_only(g, step)

    out = g.plate(at(10), SKID.plate, SKID)

    assert step_clips(out) == ["plat_valid"] and not any(isinstance(e, Transition) for e in out)
    assert (g.state, g.flags, g.rereads_plate()) == (step, [], False)


@pytest.mark.parametrize("step", LATE_STEPS)
def test_a_late_unregistered_plate_changes_nothing(step: State) -> None:
    g = lane()
    tag_only(g, step)

    out = g.plate(at(10), "B 1 ZZZ", None)

    assert step_clips(out) == ["plat_tidak_terdaftar"]
    assert (g.state, g.flags, g.rereads_plate()) == (step, ["ANPR_MISS"], True)  # read again


@pytest.mark.parametrize("step", LATE_STEPS)
def test_a_late_plate_of_another_vehicle_is_a_flag_in_warn_mode(step: State) -> None:
    g = lane("warn")
    tag_only(g, step)

    out = g.plate(at(10), TRUCK.plate, TRUCK)

    assert step_clips(out) == ["plat_tidak_terbaca"] and not any(
        isinstance(e, Transition) for e in out
    )
    assert (g.state, g.vehicle, g.flags) == (step, SKID, ["PLATE_RFID_MISMATCH"])


@pytest.mark.parametrize("step", LATE_STEPS)
@pytest.mark.parametrize(
    "rules",
    [lane("block").rules, Rules("warn", True, 6, 300, 15, tag_check=True)],
    ids=["block", "warn-tag-check"],
)
def test_a_late_plate_of_another_vehicle_holds_at_its_step_and_an_allow_returns_there(
    step: State, rules: Rules
) -> None:
    g = LaneIn(rules)
    tag_only(g, step)

    out = g.plate(at(10), TRUCK.plate, TRUCK)

    assert step_clips(out) == ["plat_tidak_terbaca"]
    assert Transition(step, State.HOLD, "PLATE_RFID_MISMATCH") in out
    assert (g.state, g.hold, g.resume, g.vehicle) == (
        State.HOLD,
        "PLATE_RFID_MISMATCH",
        step,
        SKID,
    )
    assert g.rereads_plate()  # an identity hold: the plate may be read again
    g.override(at(11), "allow", "plat diganti, STNK cocok")
    assert (g.state, g.flags) == (step, ["PLATE_RFID_MISMATCH", "OVERRIDE"])
    assert g.crew == (AMT if step is State.CHECKLIST else None)  # nothing passed is lost


@pytest.mark.parametrize("step", LATE_STEPS)
def test_the_trucks_own_plate_read_again_resolves_a_late_hold_at_its_step(step: State) -> None:
    g = lane()
    tag_only(g, step)
    g.plate(at(10), TRUCK.plate, TRUCK)

    out = g.plate(at(12), SKID.plate, SKID)

    assert Transition(State.HOLD, step, None) in out
    assert (g.state, g.hold, g.resume, g.flags) == (step, None, None, [])


def test_an_early_identity_hold_never_lends_its_resume_to_another_vehicle() -> None:
    owner = VehicleRef(uuid.uuid4(), "B 1 SPBE", "OWNER")
    g = lane()
    g.arrive(at(0))
    g.plate(at(0.5), owner.plate, owner)
    g.tick(at(6))  # RFID_MISSING, resume OPENING (the SPBE's own vehicle)

    g.rfid(at(7), "E28011700000020A1B2C3D01", SKID)  # a skid tank's tag

    assert (g.state, g.hold, g.resume) == (State.HOLD, "PLATE_RFID_MISMATCH", State.DOC_CHECK)


def test_no_plate_is_read_again_while_identifying_or_at_the_barrier() -> None:
    g = lane("warn")
    g.arrive(at(0))
    g.rfid(at(0.3), "E28011700000020A1B2C3D01", SKID)
    identifying = g.rereads_plate()  # the ANPR reads by itself here
    g.tick(at(6))
    g.number(at(7), SPA)
    g.face(at(8), "MATCH", AMT)
    g.checklist(at(9), apd_ok=True, seal_ok=True, qty_ok=None)
    opening = (g.state, g.flags, g.rereads_plate(), g.plate(at(9.5), SKID.plate, SKID))
    g.opened(at(10), uuid.uuid4())

    assert not identifying
    assert opening == (State.OPENING, ["ANPR_MISS"], False, [])
    assert (g.state, g.rereads_plate(), g.plate(at(11), SKID.plate, SKID)) == (
        State.PASSING,
        False,
        [],
    )
    assert g.flags == ["ANPR_MISS"]

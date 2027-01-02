"""The gate's lane IN over the edge API: seeded DB, scripted face models and camera, the tablet
reporting the loop, the tag, the plate and the checklist. What a vehicle does at the gate must end
up in the DB: the attempt, the visit, the document in use, the logbook (gate_events)."""

import asyncio
import time
import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import cv2
import httpx
import pytest
from helpers import ListSource, Scripted, textured
from sqlalchemy import select, text, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from test_outbox import sent

from spbe_edge.api import face as face_api
from spbe_edge.api import lanes as lanes_api
from spbe_edge.api.app import create_app
from spbe_edge.api.deps import Services
from spbe_edge.clock import SystemClock
from spbe_edge.config import EvidenceConfig, load_config
from spbe_edge.db import models as m
from spbe_edge.db import repo
from spbe_edge.devices.base import Image
from spbe_edge.devices.camera import CameraRegistry
from spbe_edge.orchestrator import controller
from spbe_edge.topics import BarrierCmd, Barriers
from spbe_edge.vision.anpr.base import PlateBox
from spbe_edge.vision.anpr.fakes import FakeDetector, FakeOcr

BASE = load_config(Path(__file__).parents[1] / "config.example.yaml")  # enforcement: warn
SIM_IO = [m.model_copy(update={"driver": "sim"}) for m in BASE.devices.io_modules]
CFG = BASE.model_copy(
    update={
        # identify_s: long enough for arrive + tag + typed plate, short for a test that waits it out
        "timeouts": BASE.timeouts.model_copy(update={"identify_s": 1.5, "face_s": 2}),
        # the tablet reports the loop here; test_io_modbus.py runs a lane on a Modbus device
        "devices": BASE.devices.model_copy(update={"io_modules": SIM_IO}),
    }
)
FACE = 1
SCRIPT = {FACE: (1, (1.0, 0.0, 0.0), 0.95)}
SKID_TAG = "E28011700000020A1B2C3D01"  # B 9123 KXA, linked to AMT-001
TRUCK_TAG = "E28011700000020A1B2C3D11"  # D 8123 ABC, of agent AGT-001
NOTE = "awak belum rekam wajah, dicek manual"  # a flagged pass opens only with a note
WAIT_S = 5.0
Sessions = async_sessionmaker[AsyncSession]
SEED_DAY = datetime(2026, 11, 15, 3, tzinfo=UTC)  # inside seed_basic's SPA and LO validity


class SeedClock(SystemClock):
    """Real seconds (the lane's timeouts run on them), counted from a day the seeded documents are
    valid: on the system date the tests failed once the SPA ran out (1 December 2026)."""

    def __init__(self) -> None:
        self._shift = SEED_DAY - datetime.now(UTC)

    def now(self) -> datetime:
        return datetime.now(UTC) + self._shift


STAFF = uuid.uuid4()
PAPER = {SKID_TAG: ("SPA", "SPA-2026-000123"), TRUCK_TAG: ("LO", "LO-2026-000456")}


def faces(n: int) -> list[Image]:
    return [textured(tag=FACE, seed=i) for i in range(n)]


@dataclass
class Gate:
    http: httpx.AsyncClient
    camera: ListSource
    db: Sessions

    async def post(
        self, path: str, body: dict[str, Any] | None = None, lane: str = "IN-1"
    ) -> dict[str, Any]:
        r = await self.http.post(f"/api/v1/lanes/{lane}/{path}", json=body or {})
        assert r.status_code == 200, r.text
        out: dict[str, Any] = r.json()
        return out

    async def until(self, state: str, lane_id: str = "IN-1") -> dict[str, Any]:
        """The lane once it reached `state` (or after WAIT_S): the face check runs in the
        background, timeouts come due as the tablet polls."""
        deadline = time.monotonic() + WAIT_S
        while True:
            lane: dict[str, Any] = (await self.http.get(f"/api/v1/lanes/{lane_id}")).json()
            if lane["state"] == state or time.monotonic() > deadline:
                return lane
            await asyncio.sleep(0.05)

    async def paper(self, tag: str, number: str | None = None) -> dict[str, Any]:
        """The gate keeper types the vehicle's SPA / LO number once the lane waits for it."""
        kind, printed = PAPER[tag]
        await self.until("DOC_CHECK")
        return await self.type_number(kind, number or printed)

    async def type_number(self, kind: str, number: str, staff: uuid.UUID = STAFF) -> dict[str, Any]:
        r = await self.http.post(
            "/api/v1/lanes/IN-1/document",
            json={"type": kind, "number": number},
            headers={"x-staff-id": str(staff)},
        )
        assert r.status_code == 200, r.text
        out: dict[str, Any] = r.json()
        return out


@pytest.fixture
async def gate(
    db: Sessions, face_key: bytes, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> AsyncIterator[Gate]:
    monkeypatch.setattr(face_api, "CAPTURE_GAP_S", 0.0)
    async with db() as s, s.begin():  # these tests walk the full flow: every optional check on
        s.add_all(m.GateSetting(key=k, enabled=True) for k in m.GATE_SWITCHES)
    camera = ListSource([])
    svc = Services(
        cfg=CFG.model_copy(update={"evidence": EvidenceConfig(dir=str(tmp_path))}),
        sessions=db,
        face=Scripted(SCRIPT).engine(),
        cameras=CameraRegistry(lambda _cfg: camera),
        face_key=face_key,
        clock=SeedClock(),
    )
    transport = httpx.ASGITransport(app=create_app(svc))
    async with httpx.AsyncClient(transport=transport, base_url="http://edge") as http:
        yield Gate(http, camera, db)
    await lanes_api.stop_lanes(svc)


async def enroll(gate: Gate, code: str) -> None:
    """The crew's face from uploaded photos (lossless PNG: the scripted models read their tag)."""
    async with gate.db() as s:
        crew_id = await s.scalar(select(m.Crew.id).where(m.Crew.code == code))
    files = [
        ("photos", (f"{i}.png", cv2.imencode(".png", img)[1].tobytes(), "image/png"))
        for i, img in enumerate(faces(3))
    ]
    assert (await gate.http.post(f"/api/v1/crews/{crew_id}/enroll", files=files)).status_code == 200


async def test_a_skid_tank_with_its_spa_and_amt_gets_a_visit_and_a_logbook(gate: Gate) -> None:
    await enroll(gate, "AMT-001")
    gate.camera.play(faces(30))

    await gate.post("arrive")
    await gate.post("rfid", {"epc": SKID_TAG})
    await gate.post("plate", {"plate": "b 9123 kxa"})  # typed, or read by the ANPR
    waiting = await gate.until("DOC_CHECK")
    await gate.paper(SKID_TAG, " spa-2026-000123  ")  # the number as typed: spaces and case fold
    lane = await gate.until("CHECKLIST")
    passing = await gate.post("checklist", {"apd_ok": True, "seal_ok": True})
    idle = await gate.post("leave")

    assert (waiting["state"], waiting["document"]) == ("DOC_CHECK", None)  # no pick for the gate
    assert (lane["flow"], lane["vehicle"]["plate"], lane["document"]["number"]) == (
        "RECEIVING",
        "B 9123 KXA",
        "SPA-2026-000123",
    )
    assert (lane["crew"]["code"], lane["flags"]) == ("AMT-001", [])
    assert (passing["state"], passing["barrier"]) == ("PASSING", "open")
    assert (idle["state"], idle["barrier"], idle["vehicle"]) == ("IDLE", "closed", None)
    async with gate.db() as s:
        visit = await s.scalar(select(m.Visit))
        assert visit is not None
        attempt = await s.get(m.Attempt, visit.in_attempt_id)
        doc = await s.get(m.Document, visit.document_id)
        checklist = await s.scalar(select(m.Checklist))
        steps = await s.scalars(
            select(m.GateEvent.payload)
            .where(m.GateEvent.type == "STATE_CHANGE")
            .order_by(m.GateEvent.ts)
        )
        logbook = [p["to"] for p in steps]
    assert attempt is not None and doc is not None and checklist is not None
    assert (visit.flow, visit.state, doc.status) == ("RECEIVING", "IN_SITE", "IN_USE")
    assert (attempt.outcome, attempt.vehicle_id) == ("PASSED", visit.vehicle_id)
    assert (checklist.apd_ok, checklist.seal_ok, checklist.attempt_id) == (True, True, attempt.id)
    assert logbook == [
        "IDENTIFYING",
        "DOC_CHECK",
        "FACE_CHECK",
        "CHECKLIST",
        "OPENING",
        "PASSING",
        "IDLE",
    ]
    # the pass's evidence: the plate camera's frame and the matched face, small JPEGs
    for kind in ("plate", "face"):
        r = await gate.http.get(f"/api/v1/lanes/IN-1/photo/{attempt.id}/{kind}.jpg")
        assert (r.status_code, r.headers["content-type"]) == (200, "image/jpeg")
        assert r.content[:2] == b"\xff\xd8"
    gone = await gate.http.get(f"/api/v1/lanes/IN-1/photo/{uuid.uuid4()}/plate.jpg")
    assert gone.status_code == 404


async def test_reset_ends_a_pass_started_by_mistake(gate: Gate) -> None:
    started = await gate.post("rfid", {"epc": SKID_TAG})
    idle = await gate.post("reset")
    again = await gate.post("reset")  # an idle lane: nothing to end

    assert started["state"] == "IDENTIFYING"
    assert (idle["state"], idle["rfid_epc"], again["state"]) == ("IDLE", None, "IDLE")
    async with gate.db() as s:
        attempt = await s.scalar(select(m.Attempt))
        steps = await s.scalars(
            select(m.GateEvent.payload)
            .where(m.GateEvent.type == "STATE_CHANGE")
            .order_by(m.GateEvent.ts)
        )
        logbook = [(p["to"], p.get("reason")) for p in steps]
    assert attempt is not None and attempt.outcome == "ABANDONED"
    assert logbook[-1] == ("IDLE", "RESET")


async def test_reset_after_the_barrier_was_told_to_open_stops_its_raise(
    gate: Gate, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A raise still being retried must not lift the barrier once the pass was ended by hand."""
    sent: list[tuple[str, str]] = []
    real = controller.LaneController._send

    def spy(self: controller.LaneController, topic: Any, payload: Any) -> None:
        if isinstance(payload, BarrierCmd):
            sent.append((payload.action, payload.reason))
        real(self, topic, payload)

    monkeypatch.setattr(controller.LaneController, "_send", spy)
    await gate.post("arrive")
    await gate.post("rfid", {"epc": TRUCK_TAG})
    await gate.post("plate", {"plate": "D 8123 ABC"})
    await gate.paper(TRUCK_TAG)
    await gate.until("CHECKLIST")
    await gate.post("checklist", {"apd_ok": True, "qty_ok": True, "notes": NOTE})
    await gate.post("reset")
    await gate.post("reset")  # idle: nothing to stop

    assert [a for a, _ in sent] == ["open", "stop"]


async def test_an_agent_truck_with_no_enrolled_driver_goes_on_flagged_in_warn_mode(
    gate: Gate,
) -> None:
    await gate.post("arrive")
    await gate.post("rfid", {"epc": TRUCK_TAG})
    await gate.post("plate", {"plate": "D 8123 ABC"})
    await gate.paper(TRUCK_TAG)
    lane = await gate.until("CHECKLIST")
    bare = {"apd_ok": True, "qty_ok": True}  # cylinders match the LO
    silent = await gate.http.post("/api/v1/lanes/IN-1/checklist", json={**bare, "notes": "  "})
    await gate.post("checklist", {**bare, "notes": "sopir baru, belum rekam wajah"})
    await gate.post("leave")

    # opening with a failed check needs the gate keeper's note; the refusal changed nothing
    assert (silent.status_code, silent.json()["detail"]) == (422, {"reason": "NOTES_REQUIRED"})

    assert (lane["flow"], lane["document"]["number"], lane["crew"]) == (
        "DISPATCH",
        "LO-2026-000456",
        None,
    )
    assert lane["flags"] == ["NO_ENROLLED_CREW"]
    async with gate.db() as s:
        visit = await s.scalar(select(m.Visit))
        checklist = await s.scalar(select(m.Checklist))
    assert visit is not None and checklist is not None
    assert (visit.flow, visit.crew_id, visit.flags) == ("DISPATCH", None, ["NO_ENROLLED_CREW"])
    assert (checklist.qty_ok, checklist.notes) == (True, "sopir baru, belum rekam wajah")


async def test_an_unknown_tag_holds_until_the_gate_keeper_rejects_it(gate: Gate) -> None:
    await gate.post("arrive")
    await gate.post("rfid", {"epc": "E2800000DEADBEEF"})  # nobody's tag
    lane = await gate.until("HOLD")
    cannot = await gate.http.post(
        "/api/v1/lanes/IN-1/override", json={"action": "allow", "reason": "sopir bilang baru"}
    )
    rejected = await gate.post("override", {"action": "reject", "reason": "tidak terdaftar"})
    await gate.post("leave")

    assert (lane["hold"], lane["can_allow"]) == ("VEHICLE_UNKNOWN", False)
    assert (cannot.status_code, cannot.json()["detail"]["reason"]) == (409, "NOTHING_TO_ALLOW")
    assert rejected["state"] == "REJECTED"
    async with gate.db() as s:
        attempt = await s.scalar(select(m.Attempt))
        override = await s.scalar(select(m.Override))
        visit = await s.scalar(select(m.Visit))
    assert attempt is not None and override is not None
    assert (attempt.outcome, visit) == ("REJECTED", None)
    assert (override.hold_code, override.action) == ("VEHICLE_UNKNOWN", "REJECT")


@pytest.mark.parametrize(
    ("code", "owner_gone", "hold"),
    [
        ("TRP-001", None, "COMPANY_INACTIVE"),
        ("TRP-001~0123456789ab", None, None),
        ("TRP-001~0123456789ab", SEED_DAY, "COMPANY_INACTIVE"),
    ],
)
async def test_a_truck_of_an_inactive_company_is_held_at_gate_in(
    gate: Gate, code: str, owner_gone: datetime | None, hold: str | None
) -> None:
    """A company the cloud's row took over (`~`) is a duplicate: its new owner counts."""
    async with gate.db() as s, s.begin():
        await s.execute(
            update(m.Company)
            .where(m.Company.code == "TRP-001")
            .values(code=code, deleted_at=SEED_DAY)
        )
        if code != "TRP-001":
            s.add(m.Company(code="TRP-001", name="X", kind="TRANSPORTER", deleted_at=owner_gone))
    await gate.post("arrive")
    await gate.post("rfid", {"epc": SKID_TAG})
    lane = await gate.until("HOLD" if hold else "DOC_CHECK")

    assert (lane["hold"], lane["can_allow"]) == (hold, False)
    assert lane["vehicle"]["plate"] == "B 9123 KXA"


async def _hold(gate: Gate) -> None:
    await gate.post("arrive")
    await gate.post("rfid", {"epc": "E2800000DEADBEEF"})  # nobody's tag
    await gate.until("HOLD")


async def _gate_keeper(gate: Gate) -> m.User:
    async with gate.db() as s, s.begin():
        site_id = await s.scalar(select(m.Lane.site_id).where(m.Lane.code == "IN-1"))
        user = m.User(code="GK-001", name="Gate", role="GATE_KEEPER", site_id=site_id, pin_hash="x")
        s.add(user)
    return user


async def test_override_records_the_gate_keeper(gate: Gate) -> None:
    user = await _gate_keeper(gate)
    await _hold(gate)

    r = await gate.http.post(
        "/api/v1/lanes/IN-1/override",
        json={"action": "reject", "reason": "tidak terdaftar"},
        headers={"x-staff-id": str(user.id)},
    )

    assert r.status_code == 200, r.text
    async with gate.db() as s:
        override = await s.scalar(select(m.Override))
        assert override is not None
        payload = (await sent(s, "overrides", override.id))[-1].payload
    assert override.user_id == user.id
    assert payload["user_code"] == "GK-001"


async def test_override_unknown_staff_stays_empty(gate: Gate) -> None:
    await _hold(gate)

    r = await gate.http.post(
        "/api/v1/lanes/IN-1/override",
        json={"action": "reject", "reason": "tidak terdaftar"},
        headers={"x-staff-id": str(uuid.uuid4())},
    )

    assert r.status_code == 200, r.text
    async with gate.db() as s:
        override = await s.scalar(select(m.Override))
    assert override is not None and override.user_id is None


async def test_override_reason_refuses_unsafe_text(gate: Gate) -> None:
    await _hold(gate)

    r = await gate.http.post(
        "/api/v1/lanes/IN-1/override",
        json={"action": "reject", "reason": "Plat tidak <terbaca> sama"},
    )

    assert (r.status_code, r.json()["detail"]) == (422, {"reason": "UNSAFE_TEXT"})
    async with gate.db() as s:
        assert await s.scalar(select(m.Override)) is None


async def test_a_failed_checklist_keeps_the_gate_shut(gate: Gate) -> None:
    await gate.post("arrive")
    await gate.post("rfid", {"epc": TRUCK_TAG})
    await gate.post("plate", {"plate": "D 8123 ABC"})
    await gate.paper(TRUCK_TAG)
    await gate.until("CHECKLIST")

    rejected = await gate.post("checklist", {"apd_ok": False, "qty_ok": True})  # no APD
    await gate.post("leave")

    assert (rejected["state"], rejected["barrier"]) == ("REJECTED", "closed")
    async with gate.db() as s:
        attempt = await s.scalar(select(m.Attempt))
        visit = await s.scalar(select(m.Visit))
    assert attempt is not None and (attempt.outcome, visit) == ("REJECTED", None)


async def test_the_lane_refuses_what_does_not_fit_its_state(gate: Gate) -> None:
    lanes = (await gate.http.get("/api/v1/lanes")).json()
    short = await gate.http.post(
        "/api/v1/lanes/IN-1/override", json={"action": "reject", "reason": "x"}
    )
    idle = await gate.http.post(
        "/api/v1/lanes/IN-1/override", json={"action": "reject", "reason": "ok"}
    )
    checklist = await gate.http.post("/api/v1/lanes/IN-1/checklist", json={"apd_ok": True})
    unknown = await gate.http.get("/api/v1/lanes/XX-9")
    no_preview = await gate.http.get("/api/v1/lanes/XX-9/plate.mjpg")

    assert [(lane["id"], lane["direction"]) for lane in lanes] == [("IN-1", "IN"), ("OUT-1", "OUT")]
    assert short.status_code == 422  # an override says why, in at least 2 characters
    assert (idle.status_code, idle.json()["detail"]["reason"]) == (409, "NOT_IN_HOLD")
    assert (checklist.status_code, checklist.json()["detail"]["reason"]) == (
        409,
        "NOT_AT_CHECKLIST",
    )
    assert (unknown.status_code, unknown.json()["detail"]["reason"]) == (404, "UNKNOWN_LANE")
    assert (no_preview.status_code, no_preview.json()["detail"]["reason"]) == (404, "UNKNOWN_LANE")


async def test_the_document_route_refuses_bad_input_and_a_lane_not_waiting_for_it(
    gate: Gate,
) -> None:
    async def send(body: dict[str, Any]) -> tuple[int, Any]:
        r = await gate.http.post(
            "/api/v1/lanes/IN-1/document", json=body, headers={"x-staff-id": str(STAFF)}
        )
        return r.status_code, r.json()["detail"]["reason"]

    idle = await send({"type": "SPA", "number": "SPA-2026-000123"})
    await gate.post("arrive")
    await gate.post("rfid", {"epc": SKID_TAG})
    await gate.post("plate", {"plate": "B 9123 KXA"})
    await gate.until("DOC_CHECK")

    assert idle == (409, "NOT_AT_DOC_CHECK")
    assert await send({"type": "DO", "number": "SPA-2026-000123"}) == (400, "BAD_TYPE")
    assert await send({"type": "SPA", "number": "X" * 51}) == (400, "BAD_NUMBER")
    still = (await gate.http.get("/api/v1/lanes/IN-1")).json()
    assert still["state"] == "DOC_CHECK"  # the refusals changed nothing


def _doc_clips(lane: dict[str, Any]) -> list[str]:
    return [v["clip"] for v in lane["voice"] if v["clip"].startswith("dokumen")]


async def test_a_blank_number_goes_on_without_a_document_silently(gate: Gate) -> None:
    user = await _gate_keeper(gate)
    await gate.post("arrive")
    await gate.post("rfid", {"epc": SKID_TAG})
    await gate.post("plate", {"plate": "B 9123 KXA"})
    await gate.until("DOC_CHECK")
    lane = await gate.type_number("SPA", "  ", staff=user.id)  # "Lanjut tanpa dokumen"
    await gate.until("CHECKLIST")
    checklist = (await gate.http.get("/api/v1/lanes/IN-1")).json()["checklist"]
    await gate.post("checklist", {"apd_ok": True, "seal_ok": True, "notes": NOTE})
    await gate.post("leave")

    assert lane["state"] in ("FACE_CHECK", "CHECKLIST") and lane["hold"] is None
    assert (lane["document"], lane["typed_document"], _doc_clips(lane)) == (None, None, [])
    assert not any(f.startswith("DOC_") for f in lane["flags"])
    doc_row = next(r for r in checklist if r["key"] == "document")
    assert (doc_row["mark"], doc_row["by"]) == ("manual", "GK-001 Gate")
    async with gate.db() as s:
        visit = await s.scalar(select(m.Visit))
        assert visit is not None
        out = (await sent(s, "visits", visit.id))[-1].payload
        steps = await s.scalars(
            select(m.GateEvent.payload)
            .where(m.GateEvent.type == "STATE_CHANGE")
            .order_by(m.GateEvent.ts)
        )
        skipped = [p for p in steps if p.get("reason") == "NO_DOCUMENT"]
    assert visit.document_id is None and out.get("document_id") is None  # synced as doc_check off
    assert len(skipped) == 1 and skipped[0]["from"] == "DOC_CHECK"
    assert (skipped[0]["typed"]["number"], skipped[0]["typed"]["user_code"]) == ("", "GK-001")
    assert skipped[0]["typed"]["document_id"] is None


async def test_a_blank_number_after_a_document_hold_goes_on_without_one(gate: Gate) -> None:
    await gate.post("arrive")
    await gate.post("rfid", {"epc": SKID_TAG})
    await gate.post("plate", {"plate": "B 9123 KXA"})
    held = await gate.paper(SKID_TAG, "SPA-0000")
    on = await gate.type_number("SPA", "")

    assert (held["hold"], _doc_clips(held)) == ("DOC_NOT_FOUND", ["dokumen_tidak_valid"])
    assert on["state"] in ("FACE_CHECK", "CHECKLIST") and on["hold"] is None
    assert (on["document"], on["typed_document"]) == (None, None)  # the failed number dropped
    assert _doc_clips(on) == ["dokumen_tidak_valid"]  # nothing more said


async def test_a_lo_taken_by_one_truck_holds_the_next_that_types_it(gate: Gate) -> None:
    await through_in(gate, TRUCK_TAG, "D 8123 ABC", {"qty_ok": True})  # LO now IN_USE

    await gate.post("arrive")
    await gate.post("rfid", {"epc": TRUCK_TAG})
    await gate.post("plate", {"plate": "D 8123 ABC"})
    held = await gate.paper(TRUCK_TAG)

    assert (held["state"], held["hold"], held["can_allow"]) == ("HOLD", "DOC_USED", True)


async def test_a_number_nobody_issued_holds_and_a_reasoned_allow_goes_on(gate: Gate) -> None:
    await gate.post("arrive")
    await gate.post("rfid", {"epc": SKID_TAG})
    await gate.post("plate", {"plate": "B 9123 KXA"})
    held = await gate.paper(SKID_TAG, "SPA-0000")
    allowed = await gate.post("override", {"action": "allow", "reason": "nomor SPA salah ketik"})
    typed = {"type": "SPA", "number": "SPA-0000", "code": "DOC_NOT_FOUND"}

    assert (held["hold"], held["document"], held["typed_document"]) == (
        "DOC_NOT_FOUND",
        None,
        typed,
    )
    assert allowed["state"] in ("FACE_CHECK", "CHECKLIST") and allowed["document"] is None
    assert allowed["typed_document"] == typed  # shown on the lane, never the visit's document


async def test_a_typo_holds_and_the_right_number_typed_again_goes_on(gate: Gate) -> None:
    await gate.post("arrive")
    await gate.post("rfid", {"epc": SKID_TAG})
    await gate.post("plate", {"plate": "B 9123 KXA"})
    typo = await gate.paper(SKID_TAG, "SPA-2026-00123")
    nothing = await gate.http.post("/api/v1/lanes/IN-1/document")  # no body, no staff
    again = await gate.type_number("SPA", "SPA-2026-000123")
    lane = await gate.until("CHECKLIST")
    await gate.post("checklist", {"apd_ok": True, "seal_ok": True, "notes": NOTE})
    await gate.post("leave")

    assert (typo["state"], typo["hold"]) == ("HOLD", "DOC_NOT_FOUND")
    assert nothing.status_code == 422
    assert typo["typed_document"]["number"] == "SPA-2026-00123"
    assert (again["hold"], again["document"]["number"]) == (None, "SPA-2026-000123")
    assert again["typed_document"] is None  # the right one bound: the failed one gone
    assert lane["document"]["number"] == "SPA-2026-000123"
    async with gate.db() as s:
        visit = await s.scalar(select(m.Visit))
        doc = await s.get(m.Document, visit.document_id) if visit else None
    assert doc is not None and doc.status == "IN_USE"


async def test_the_lane_that_loses_the_race_for_a_document_is_held_on_it(gate: Gate) -> None:
    await gate.post("arrive")
    await gate.post("rfid", {"epc": SKID_TAG})
    await gate.post("plate", {"plate": "B 9123 KXA"})
    await gate.paper(SKID_TAG)
    await gate.until("CHECKLIST")
    async with gate.db() as s, s.begin():  # another lane opened its gate on the same SPA
        doc = await s.scalar(select(m.Document).where(m.Document.number == "SPA-2026-000123"))
        assert doc is not None
        doc.status = "IN_USE"

    held = await gate.post("checklist", {"apd_ok": True, "seal_ok": True, "notes": NOTE})
    allowed = await gate.post("override", {"action": "allow", "reason": "SPA dicek ke kantor"})

    assert (held["state"], held["hold"], held["document"], held["barrier"]) == (
        "HOLD",
        "DOC_USED",
        None,
        "closed",
    )
    assert (allowed["state"], allowed["document"], allowed["barrier"]) == ("PASSING", None, "open")
    async with gate.db() as s:
        visit = await s.scalar(select(m.Visit))
    assert visit is not None and visit.document_id is None


@pytest.mark.parametrize(
    ("change", "code"),
    [
        ({"status": "CANCELLED"}, "DOC_CANCELLED"),  # the cloud cancelled it meanwhile
        ({"valid_to": SEED_DAY - timedelta(days=1)}, "DOC_EXPIRED"),  # ran out during the checklist
    ],
)
async def test_a_document_that_went_bad_before_the_gate_opened_holds_the_lane_on_it(
    gate: Gate, change: dict[str, Any], code: str
) -> None:
    await gate.post("arrive")
    await gate.post("rfid", {"epc": SKID_TAG})
    await gate.post("plate", {"plate": "B 9123 KXA"})
    await gate.paper(SKID_TAG)
    await gate.until("CHECKLIST")
    async with gate.db() as s, s.begin():
        doc = await s.scalar(select(m.Document).where(m.Document.number == "SPA-2026-000123"))
        assert doc is not None
        for name, value in change.items():
            setattr(doc, name, value)

    held = await gate.post("checklist", {"apd_ok": True, "seal_ok": True, "notes": NOTE})

    assert (held["state"], held["hold"], held["document"], held["barrier"]) == (
        "HOLD",
        code,
        None,
        "closed",
    )
    async with gate.db() as s:
        assert await s.scalar(select(m.Visit)) is None
        doc = await s.scalar(select(m.Document).where(m.Document.number == "SPA-2026-000123"))
    assert doc is not None and doc.status != "IN_USE"  # not taken by this lane


async def test_only_the_step_the_number_caused_carries_who_typed_it(gate: Gate) -> None:
    await gate.post("arrive")
    await gate.post("rfid", {"epc": TRUCK_TAG})
    await gate.post("plate", {"plate": "D 8123 ABC"})
    await gate.paper(TRUCK_TAG)  # no driver enrolled: NO_ENROLLED_CREW follows in the same event
    await gate.until("CHECKLIST")

    async with gate.db() as s:
        steps = await s.scalars(
            select(m.GateEvent.payload)
            .where(m.GateEvent.type == "STATE_CHANGE")
            .order_by(m.GateEvent.ts)
        )
        payloads = list(steps)
    assert [p["to"] for p in payloads if "typed" in p] == ["FACE_CHECK"]
    assert [p["to"] for p in payloads][-2:] == ["FACE_CHECK", "CHECKLIST"]


async def test_a_truck_typed_in_and_out_leaves_its_lo_consumed(gate: Gate) -> None:
    visit_id = await through_in(gate, TRUCK_TAG, "D 8123 ABC", {"qty_ok": True})
    async with gate.db() as s:
        lo = await s.scalar(select(m.Document).where(m.Document.number == "LO-2026-000456"))
        assert lo is not None
        assert lo.status == "IN_USE"

    await at_out(gate, TRUCK_TAG, "D 8123 ABC", "HOLD")
    samples = [{"weight_kg": 8.1, "leak_ok": True}]
    await record(
        gate,
        m.QcSampling(
            visit_id=visit_id, samples=samples, agent_rep_name="Budi", signature_ref="s/qc.png"
        ),
    )
    await gate.post("recheck", lane="OUT-1")
    passing = await gate.post("exit-qty", {"qty": 560}, lane="OUT-1")  # the LO's cylinders
    await gate.post("leave", lane="OUT-1")

    assert passing["state"] == "PASSING"
    async with gate.db() as s:
        lo = await s.scalar(select(m.Document).where(m.Document.number == "LO-2026-000456"))
        visit = await s.get(m.Visit, visit_id)
    assert lo is not None and visit is not None
    assert (lo.status, visit.state) == ("CONSUMED", "COMPLETED")


async def test_a_tag_of_a_truck_still_inside_shows_it_and_a_cancel_lets_it_in_again(
    gate: Gate,
) -> None:
    user = await _gate_keeper(gate)
    visit_id = await through_in(gate, TRUCK_TAG, "D 8123 ABC", {"qty_ok": True})
    url, vid = "/api/v1/lanes/IN-1/cancel-visit", str(visit_id)
    refused = await gate.http.post(url, json={"visit_id": vid, "reason": "uji ulang tag"})

    shown = await gate.post("rfid", {"epc": TRUCK_TAG})  # its visit is open: no pass starts
    short = await gate.http.post(url, json={"visit_id": vid, "reason": "u"})  # under 2
    other = await gate.http.post(
        url, json={"visit_id": str(uuid.uuid4()), "reason": "uji ulang tag"}
    )
    r = await gate.http.post(
        url,
        json={"visit_id": vid, "reason": "uji ulang tag di gate"},
        headers={"x-staff-id": str(user.id)},
    )
    again = await gate.post("rfid", {"epc": TRUCK_TAG})

    assert refused.status_code == 409  # nothing shown inside yet
    assert (shown["state"], shown["inside"]["plate"]) == ("IDLE", "D 8123 ABC")
    assert shown["inside"]["visit_id"] == str(visit_id)
    assert short.status_code == 422
    assert other.status_code == 409  # not the visit shown: nothing cancelled
    assert r.status_code == 200, r.text
    assert r.json()["inside"] is None
    assert (again["state"], again["inside"]) == ("IDENTIFYING", None)
    async with gate.db() as s:
        visit = await s.get(m.Visit, visit_id)
        lo = await s.scalar(select(m.Document).where(m.Document.number == "LO-2026-000456"))
        step = (
            await s.scalar(
                select(m.GateEvent.payload).where(
                    m.GateEvent.type == "OVERRIDE", m.GateEvent.attempt_id == visit.in_attempt_id
                )
            )
            if visit
            else None
        )
    assert visit is not None and lo is not None and step is not None
    assert (visit.state, "CANCELLED_AT_GATE" in visit.flags) == ("CANCELLED", True)
    assert lo.status == "IN_USE"  # never lowered (contract 4.8)
    assert (step["action"], step["reason"], step["user"]) == (
        "cancel_visit",
        "uji ulang tag di gate",
        str(user.id),
    )


async def test_to_exit_needs_who_asks_and_a_truck_in_hand(gate: Gate) -> None:
    url = "/api/v1/lanes/IN-1/to-exit"
    nobody = await gate.http.post(url)
    idle = await gate.http.post(url, headers={"x-staff-id": str(uuid.uuid4())})

    assert nobody.status_code == 422
    assert (idle.status_code, idle.json()["detail"]["reason"]) == (409, "NOT_LEAVING")


async def test_who_typed_the_number_is_in_the_logbook_step_it_caused(gate: Gate) -> None:
    user = await _gate_keeper(gate)
    await gate.post("arrive")
    await gate.post("rfid", {"epc": SKID_TAG})
    await gate.post("plate", {"plate": "B 9123 KXA"})
    await gate.until("DOC_CHECK")
    await gate.type_number("SPA", "SPA-2026-000123", staff=user.id)

    async with gate.db() as s:
        steps = await s.scalars(
            select(m.GateEvent.payload)
            .where(m.GateEvent.type == "STATE_CHANGE")
            .order_by(m.GateEvent.ts)
        )
        typed = [p["typed"] for p in steps if "typed" in p]
    assert len(typed) == 1
    assert (typed[0]["staff_id"], typed[0]["user_code"]) == (str(user.id), "GK-001")
    assert typed[0]["number"] == "SPA-2026-000123" and typed[0]["document_id"] is not None


# --- lane OUT: what happened inside, then the Good Received / Good Issue -------------------------


async def inside(gate: Gate) -> list[m.Visit]:
    async with gate.db() as s:
        return list(await s.scalars(select(m.Visit).where(m.Visit.state == "IN_SITE")))


async def record(gate: Gate, row: m.UnloadingParam | m.QcSampling) -> None:
    """What the web app's Proses page writes for a visit."""
    async with gate.db() as s, s.begin():
        s.add(row)


async def through_in(gate: Gate, tag: str, plate: str, checks: dict[str, bool]) -> uuid.UUID:
    """A vehicle let in at IN-1 (no enrolled crew: flagged in warn mode); its visit's id."""
    await gate.post("arrive")
    await gate.post("rfid", {"epc": tag})
    await gate.post("plate", {"plate": plate})
    await gate.paper(tag)
    await gate.until("CHECKLIST")
    await gate.post("checklist", {"apd_ok": True, **checks, "notes": NOTE})
    await gate.post("leave")
    visits = await inside(gate)
    assert len(visits) == 1
    return visits[0].id


async def at_out(gate: Gate, tag: str, plate: str, state: str) -> dict[str, Any]:
    await gate.post("arrive", lane="OUT-1")
    await gate.post("rfid", {"epc": tag}, lane="OUT-1")
    await gate.post("plate", {"plate": plate}, lane="OUT-1")
    return await gate.until(state, "OUT-1")


async def test_a_skid_tank_leaves_once_unloaded_with_its_good_received(gate: Gate) -> None:
    visit_id = await through_in(gate, SKID_TAG, "B 9123 KXA", {"seal_ok": True})

    held = await at_out(gate, SKID_TAG, "B 9123 KXA", "HOLD")
    for phase, level in (("START", 85.0), ("END", 12.5)):
        reading = {"level_pct": level, "pressure_kgcm2": 7.2, "temp_c": 29.5}
        await record(
            gate,
            m.UnloadingParam(
                visit_id=visit_id, phase=phase, source="MANUAL", ts=datetime.now(UTC), **reading
            ),
        )
    lane = await gate.post("recheck", lane="OUT-1")
    passing = await gate.post("exit-qty", {"qty": 14950}, lane="OUT-1")
    await gate.post("leave", lane="OUT-1")

    assert (held["hold"], held["direction"], held["visit_id"]) == (
        "UNLOADING_INCOMPLETE",
        "OUT",
        str(visit_id),
    )
    assert (lane["state"], lane["document"]["number"]) == ("EXIT_CHECK", "SPA-2026-000123")
    assert (passing["state"], passing["barrier"]) == ("PASSING", "open")
    async with gate.db() as s:
        visit = await s.scalar(select(m.Visit))
        gr = await s.scalar(select(m.Transaction))
        assert visit is not None and gr is not None
        doc = await s.get(m.Document, visit.document_id)
        out = await s.get(m.Attempt, visit.out_attempt_id)
    assert doc is not None and out is not None
    assert (visit.state, visit.gate_out_at is not None, doc.status) == (
        "COMPLETED",
        True,
        "CONSUMED",
    )
    assert (gr.kind, gr.qty, gr.uom, gr.qty_document, gr.variance) == (
        "GR",
        14950,
        "KG",
        15000,
        -50,
    )
    assert out.outcome == "PASSED"
    assert await inside(gate) == []  # nobody inside any more


async def test_an_agent_truck_short_of_its_lo_leaves_only_when_allowed(gate: Gate) -> None:
    visit_id = await through_in(gate, TRUCK_TAG, "D 8123 ABC", {"qty_ok": True})

    held = await at_out(gate, TRUCK_TAG, "D 8123 ABC", "HOLD")
    samples = [{"weight_kg": 8.1, "leak_ok": True}, {"weight_kg": 8.0, "leak_ok": True}]
    await record(
        gate,
        m.QcSampling(
            visit_id=visit_id,
            samples=samples,
            agent_rep_name="Budi Santoso",
            signature_ref="signatures/qc.png",
        ),
    )
    await gate.post("recheck", lane="OUT-1")
    no_count = await gate.http.post("/api/v1/lanes/OUT-1/exit-qty", json={})
    short = await gate.post("exit-qty", {"qty": 550}, lane="OUT-1")
    allowed = await gate.post(
        "override", {"action": "allow", "reason": "10 tabung bocor ditahan"}, lane="OUT-1"
    )

    assert held["hold"] == "QC_MISSING"
    assert (no_count.status_code, no_count.json()["detail"]["reason"]) == (422, "QTY_REQUIRED")
    assert (short["hold"], allowed["state"]) == ("QTY_MISMATCH", "PASSING")
    async with gate.db() as s:
        visit = await s.scalar(select(m.Visit))
        gi = await s.scalar(select(m.Transaction))
    assert visit is not None and gi is not None
    assert (gi.kind, gi.qty, gi.uom, gi.variance) == ("GI", 550, "CYL", -10)
    assert {"QTY_MISMATCH", "OVERRIDE"} <= set(visit.flags)


async def test_a_vehicle_with_no_visit_inside_holds_at_the_exit(gate: Gate) -> None:
    held = await at_out(gate, SKID_TAG, "B 9123 KXA", "HOLD")

    assert (held["hold"], held["can_allow"]) == ("NO_OPEN_VISIT", True)


async def test_each_pass_through_the_gate_is_recorded_with_its_steps(gate: Gate) -> None:
    await through_in(gate, TRUCK_TAG, "D 8123 ABC", {"qty_ok": True})
    await gate.post("arrive")
    await gate.post("rfid", {"epc": "E2800000DEADBEEF"})
    await gate.until("HOLD")
    await gate.post("override", {"action": "reject", "reason": "tidak terdaftar"})
    await gate.post("leave")

    async with gate.db() as s:
        attempts = list(await s.scalars(select(m.Attempt).order_by(m.Attempt.started_at)))
        visit = await s.scalar(select(m.Visit))
        doc = await s.get(m.Document, visit.document_id) if visit else None
        steps = await s.scalars(
            select(m.GateEvent)
            .where(m.GateEvent.attempt_id == attempts[0].id)
            .order_by(m.GateEvent.ts)
        )
        moves = [e.payload.get("to") for e in steps if e.type == "STATE_CHANGE"]

    assert [(a.outcome, a.vehicle_id is not None) for a in attempts] == [
        ("PASSED", True),
        ("REJECTED", False),  # no vehicle known
    ]
    assert visit is not None and visit.in_attempt_id == attempts[0].id
    assert doc is not None and doc.number == "LO-2026-000456"
    assert moves[:2] == ["IDENTIFYING", "DOC_CHECK"]


# --- a truck photo instead of the gate's ANPR camera (simulation) --------------------------------


@pytest.fixture
async def photo_gate(db: Sessions, face_key: bytes) -> AsyncIterator[Gate]:
    """The gate with plate models that read B 9123 KXA in any picture (no camera frames)."""
    camera = ListSource([])
    box = PlateBox((10, 10, 120, 40), 0.9)
    svc = Services(
        cfg=CFG,
        sessions=db,
        face=Scripted(SCRIPT).engine(),
        cameras=CameraRegistry(lambda _cfg: camera),
        face_key=face_key,
        clock=SeedClock(),
        anpr=(FakeDetector([box]), FakeOcr([("B 9123 KXA", 0.95)])),
    )
    transport = httpx.ASGITransport(app=create_app(svc))
    async with httpx.AsyncClient(transport=transport, base_url="http://edge") as http:
        yield Gate(http, camera, db)
    await lanes_api.stop_lanes(svc)


def jpeg(img: Image) -> bytes:
    ok, buf = cv2.imencode(".jpg", img)
    assert ok
    return buf.tobytes()


async def test_a_truck_photo_reads_the_plate_like_the_camera_would(photo_gate: Gate) -> None:
    g = photo_gate
    await g.post("arrive")
    await g.post("rfid", {"epc": SKID_TAG})

    r = await g.http.post(
        "/api/v1/lanes/IN-1/plate-photo",
        files={"photo": ("truk.jpg", jpeg(textured()), "image/jpeg")},
    )
    junk = await g.http.post(
        "/api/v1/lanes/IN-1/plate-photo", files={"photo": ("x.jpg", b"not a picture", "image/jpeg")}
    )

    assert r.status_code == 200, r.text
    lane = r.json()
    assert (lane["plate"], lane["vehicle"]["plate"]) == ("B 9123 KXA", "B 9123 KXA")
    assert lane["state"] != "IDENTIFYING"  # tag and plate agree: identified at once
    assert lane["plate_read"]["conf"] == pytest.approx(0.95)
    assert (junk.status_code, junk.json()["detail"]["reason"]) == (422, "BAD_IMAGE")


async def test_a_photo_needs_the_plate_models(gate: Gate) -> None:
    await gate.post("arrive")

    r = await gate.http.post(
        "/api/v1/lanes/IN-1/plate-photo",
        files={"photo": ("truk.jpg", jpeg(textured()), "image/jpeg")},
    )

    assert (r.status_code, r.json()["detail"]["reason"]) == (503, "NO_ANPR_MODELS")


async def test_a_photo_on_an_idle_lane_brings_the_vehicle_to_the_gate(photo_gate: Gate) -> None:
    r = await photo_gate.http.post(
        "/api/v1/lanes/IN-1/plate-photo",
        files={"photo": ("truk.jpg", jpeg(textured()), "image/jpeg")},
    )

    assert r.status_code == 200, r.text
    assert (r.json()["state"], r.json()["plate"]) == ("IDENTIFYING", "B 9123 KXA")  # tag awaited


async def _unknown(g: Gate) -> dict[str, Any]:
    """Every switch on (the voice too); a truck with no tag and no plate read: HOLD VEHICLE_UNKNOWN.
    A known tag never needs the plate read again: its plate stands in (Abel 2026-12-23)."""
    async with g.db() as s, s.begin():
        for k in m.GATE_SWITCHES:
            await s.merge(m.GateSetting(key=k, enabled=True))
    await g.post("arrive")
    return await g.until("HOLD")


def _step_clips(lane: dict[str, Any]) -> list[str]:
    return [v["clip"] for v in lane["voice"] if not v["clip"].startswith("eja_")]


async def test_a_known_tag_with_no_plate_read_shows_its_plate_and_needs_no_reread(
    photo_gate: Gate,
) -> None:
    async with photo_gate.db() as s, s.begin():
        for k in m.GATE_SWITCHES:
            await s.merge(m.GateSetting(key=k, enabled=True))
    await photo_gate.post("arrive")
    await photo_gate.post("rfid", {"epc": SKID_TAG})
    lane = await photo_gate.until("DOC_CHECK")  # the camera has no frame

    r = await photo_gate.http.post("/api/v1/lanes/IN-1/reread-plate")

    assert (lane["plate"], lane["flags"], lane["plate_reread"]) == ("B 9123 KXA", [], False)
    assert _step_clips(lane) == ["rfid_valid", "plat_valid"]
    assert (r.status_code, r.json()["detail"]["reason"]) == (409, "NOT_REREADING")


async def test_reread_plate_reads_the_lanes_camera_on_an_identity_hold(photo_gate: Gate) -> None:
    g = photo_gate
    idle = await g.http.post("/api/v1/lanes/IN-1/reread-plate")
    lane = await _unknown(g)
    g.camera.play([textured()])  # the plate models read B 9123 KXA in it

    r = await g.http.post("/api/v1/lanes/IN-1/reread-plate")

    assert (idle.status_code, idle.json()["detail"]["reason"]) == (409, "NOT_REREADING")
    assert (lane["hold"], lane["plate_reread"]) == ("VEHICLE_UNKNOWN", True)
    assert r.status_code == 200, r.text
    assert r.json()["plate"] == "B 9123 KXA"


async def test_reread_plate_that_reads_nothing_says_so_again(photo_gate: Gate) -> None:
    await _unknown(photo_gate)  # the camera has no frame

    r = await photo_gate.http.post("/api/v1/lanes/IN-1/reread-plate")
    lane = (await photo_gate.http.get("/api/v1/lanes/IN-1")).json()

    assert (r.status_code, r.json()["detail"]["reason"]) == (422, "NO_PLATE_READ")
    assert _step_clips(lane)[-1] == "plat_tidak_terbaca"
    assert (lane["state"], lane["hold"], lane["plate_reread"]) == ("HOLD", "VEHICLE_UNKNOWN", True)


async def test_a_second_reread_while_one_runs_is_refused(photo_gate: Gate) -> None:
    await _unknown(photo_gate)  # the camera has no frame: the first read runs identify_s

    first = asyncio.create_task(photo_gate.http.post("/api/v1/lanes/IN-1/reread-plate"))
    await asyncio.sleep(0.2)
    second = await photo_gate.http.post("/api/v1/lanes/IN-1/reread-plate")

    assert (second.status_code, second.json()["detail"]["reason"]) == (409, "REREAD_BUSY")
    assert (await first).json()["detail"]["reason"] == "NO_PLATE_READ"


async def test_reread_plate_needs_the_plate_models(gate: Gate) -> None:
    await _unknown(gate)

    r = await gate.http.post("/api/v1/lanes/IN-1/reread-plate")

    assert (r.status_code, r.json()["detail"]["reason"]) == (503, "NO_ANPR_MODELS")


async def test_retry_face_is_taken_from_a_flagged_checklist_not_a_clean_one(gate: Gate) -> None:
    await gate.post("arrive")  # no driver enrolled: warn mode flags NO_ENROLLED_CREW
    await gate.post("rfid", {"epc": TRUCK_TAG})
    await gate.post("plate", {"plate": "D 8123 ABC"})
    await gate.paper(TRUCK_TAG)
    flagged = await gate.until("CHECKLIST")

    retried = await gate.post("retry-face")
    rescanned = await gate.until("CHECKLIST")  # still nobody to check: flagged again
    await gate.post("reset")
    await enroll(gate, "AMT-001")
    gate.camera.play(faces(30))
    await gate.post("arrive")
    await gate.post("rfid", {"epc": SKID_TAG})
    await gate.post("plate", {"plate": "B 9123 KXA"})
    await gate.paper(SKID_TAG)
    clean = await gate.until("CHECKLIST")
    refused = await gate.http.post("/api/v1/lanes/IN-1/retry-face")

    assert (flagged["flags"], flagged["face_rescan"]) == (["NO_ENROLLED_CREW"], True)
    assert (retried["state"], retried["flags"], retried["crew"]) == ("FACE_CHECK", [], None)
    assert (rescanned["state"], rescanned["flags"]) == ("CHECKLIST", ["NO_ENROLLED_CREW"])
    assert _step_clips(rescanned).count("wajah_tidak_terdaftar") == 2  # an explicit retry
    assert (clean["flags"], clean["face_rescan"]) == ([], False)
    assert (refused.status_code, refused.json()["detail"]["reason"]) == (409, "NOT_A_FACE_HOLD")


async def test_an_idle_lane_shows_the_switches_as_they_are_now(
    gate: Gate, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Before its first vehicle the lane held the rules' defaults, all checks on: the tablet drew
    Cek keluar on OUT-1 with the switch off (Abel 2026-12-08)."""
    monkeypatch.setattr(controller, "SWITCHES_EVERY", timedelta(0))
    on = (await gate.http.get("/api/v1/lanes/OUT-1")).json()
    async with gate.db() as s, s.begin():
        row = await s.get(m.GateSetting, "exit_check")
        assert row is not None
        row.enabled = False
    off = (await gate.http.get("/api/v1/lanes/OUT-1")).json()

    assert (on["state"], on["exit_check"], off["exit_check"]) == ("IDLE", True, False)


@pytest.mark.parametrize(
    ("rule", "which"),
    [("left", "left"), (None, "both"), ("unreadable", "both")],
    ids=["rule-left", "no-row-both", "read-failure-both"],
)
async def test_the_barrier_opens_by_the_vehicle_types_rule(
    gate: Gate, monkeypatch: pytest.MonkeyPatch, rule: str | None, which: str
) -> None:
    """A two-barrier lane opens what the Developer set for the vehicle type; no rule, or rules
    that cannot be read, open both, and the pass is recorded all the same."""
    if rule == "unreadable":  # a real DB error inside the pass's transaction

        async def broken(s: AsyncSession) -> dict[str, str]:
            await s.execute(text("SELECT * FROM no_such_table"))
            return {}

        monkeypatch.setattr(repo, "barrier_rules", broken)
    elif rule is not None:
        async with gate.db() as s, s.begin():
            s.add(m.BarrierRule(vehicle_type="AGENT_TRUCK", barriers=rule))
    opened: list[str] = []
    real = controller.LaneController._open_barrier

    def spy(self: controller.LaneController, why: str, w: Barriers) -> None:
        opened.append(w)
        real(self, why, w)

    monkeypatch.setattr(controller.LaneController, "_open_barrier", spy)
    await gate.post("arrive")
    await gate.post("rfid", {"epc": TRUCK_TAG})
    await gate.post("plate", {"plate": "D 8123 ABC"})
    await gate.paper(TRUCK_TAG)
    await gate.until("CHECKLIST")
    passing = await gate.post("checklist", {"apd_ok": True, "qty_ok": True, "notes": NOTE})

    assert (passing["state"], opened) == ("PASSING", [which])
    async with gate.db() as s:
        assert await s.scalar(select(m.Visit)) is not None


async def test_a_vehicle_that_passed_lowers_the_barriers_one_never_opened_does_not(
    gate: Gate, monkeypatch: pytest.MonkeyPatch
) -> None:
    """IN and OUT may share the barriers: only the lane that opened them lowers them."""
    sent_cmds: list[BarrierCmd] = []
    real = controller.LaneController._send

    def spy(self: controller.LaneController, topic: Any, payload: Any) -> None:
        if isinstance(payload, BarrierCmd):
            sent_cmds.append(payload)
        real(self, topic, payload)

    monkeypatch.setattr(controller.LaneController, "_send", spy)
    await gate.post("arrive")
    await gate.post("leave")  # backed out before any check: nothing was opened
    backed_out = list(sent_cmds)
    await gate.post("arrive")
    await gate.post("rfid", {"epc": TRUCK_TAG})
    await gate.post("plate", {"plate": "D 8123 ABC"})
    await gate.paper(TRUCK_TAG)
    await gate.until("CHECKLIST")
    await gate.post("checklist", {"apd_ok": True, "qty_ok": True, "notes": NOTE})
    await gate.post("leave")

    assert backed_out == []
    assert [(c.action, c.reason, c.which) for c in sent_cmds] == [
        ("open", "PASS_IN", "both"),
        ("close", "LEFT", "both"),
    ]

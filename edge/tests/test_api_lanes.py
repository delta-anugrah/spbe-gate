"""The gate's lane IN over the edge API: seeded DB, scripted face models and camera, the tablet
reporting the loop, the tag, the plate and the checklist. What a vehicle does at the gate must end
up in the DB: the attempt, the visit, the document in use, the logbook (gate_events)."""

import asyncio
import time
from collections.abc import AsyncIterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx
import pytest
from helpers import ListSource, Scripted, textured
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from spbe_edge.api import face as face_api
from spbe_edge.api import lanes as lanes_api
from spbe_edge.api.app import create_app
from spbe_edge.api.deps import Services
from spbe_edge.config import load_config
from spbe_edge.db import models as m
from spbe_edge.devices.base import Image
from spbe_edge.devices.camera import CameraRegistry

BASE = load_config(Path(__file__).parents[1] / "config.example.yaml")  # enforcement: warn
CFG = BASE.model_copy(
    # identify_s: long enough for arrive + tag + typed plate, short for the test that waits it out
    update={"timeouts": BASE.timeouts.model_copy(update={"identify_s": 1.5, "face_s": 2})}
)
FACE = 1
SCRIPT = {FACE: (1, (1.0, 0.0, 0.0), 0.95)}
SKID_TAG = "E28011700000020A1B2C3D01"  # B 9123 KXA, linked to AMT-001
TRUCK_TAG = "E28011700000020A1B2C3D11"  # D 8123 ABC, of agent AGT-001
WAIT_S = 5.0
Sessions = async_sessionmaker[AsyncSession]


def faces(n: int) -> list[Image]:
    return [textured(tag=FACE, seed=i) for i in range(n)]


@dataclass
class Gate:
    http: httpx.AsyncClient
    camera: ListSource
    db: Sessions

    async def post(self, path: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
        r = await self.http.post(f"/api/lanes/IN-1/{path}", json=body or {})
        assert r.status_code == 200, r.text
        lane: dict[str, Any] = r.json()
        return lane

    async def until(self, state: str) -> dict[str, Any]:
        """The lane once it reached `state` (or after WAIT_S): the face check runs in the
        background, timeouts come due as the tablet polls."""
        deadline = time.monotonic() + WAIT_S
        while True:
            lane: dict[str, Any] = (await self.http.get("/api/lanes/IN-1")).json()
            if lane["state"] == state or time.monotonic() > deadline:
                return lane
            await asyncio.sleep(0.05)


@pytest.fixture
async def gate(
    db: Sessions, face_key: bytes, monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[Gate]:
    monkeypatch.setattr(face_api, "CAPTURE_GAP_S", 0.0)
    camera = ListSource([])
    svc = Services(
        cfg=CFG,
        sessions=db,
        face=Scripted(SCRIPT).engine(),
        cameras=CameraRegistry(lambda _cfg: camera),
        face_key=face_key,
    )
    transport = httpx.ASGITransport(app=create_app(svc, tablet_dir=None))
    async with httpx.AsyncClient(transport=transport, base_url="http://edge") as http:
        yield Gate(http, camera, db)
    await lanes_api.stop_lanes(svc)


async def enroll(gate: Gate, code: str) -> None:
    async with gate.db() as s:
        crew_id = await s.scalar(select(m.Crew.id).where(m.Crew.code == code))
    gate.camera.play(faces(6))
    assert (await gate.http.post(f"/api/crews/{crew_id}/enroll")).status_code == 200


async def test_a_skid_tank_with_its_spa_and_amt_gets_a_visit_and_a_logbook(gate: Gate) -> None:
    await enroll(gate, "AMT-001")
    gate.camera.play(faces(30))

    await gate.post("arrive")
    await gate.post("rfid", {"epc": SKID_TAG})
    await gate.post("plate", {"plate": "b 9123 kxa"})  # typed, or read by the ANPR
    lane = await gate.until("CHECKLIST")
    passing = await gate.post("checklist", {"apd_ok": True, "seal_ok": True})
    idle = await gate.post("leave")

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


async def test_an_agent_truck_with_no_enrolled_driver_goes_on_flagged_in_warn_mode(
    gate: Gate,
) -> None:
    await gate.post("arrive")
    await gate.post("rfid", {"epc": TRUCK_TAG})
    await gate.post("plate", {"plate": "D 8123 ABC"})
    lane = await gate.until("CHECKLIST")
    await gate.post("checklist", {"apd_ok": True, "qty_ok": True})  # cylinders match the LO
    await gate.post("leave")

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
    assert checklist.qty_ok is True


async def test_an_unknown_tag_holds_until_the_gate_keeper_rejects_it(gate: Gate) -> None:
    await gate.post("arrive")
    await gate.post("rfid", {"epc": "E2800000DEADBEEF"})  # nobody's tag
    lane = await gate.until("HOLD")
    cannot = await gate.http.post(
        "/api/lanes/IN-1/override", json={"action": "allow", "reason": "sopir bilang baru"}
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


async def test_a_failed_checklist_keeps_the_gate_shut(gate: Gate) -> None:
    await gate.post("arrive")
    await gate.post("rfid", {"epc": TRUCK_TAG})
    await gate.post("plate", {"plate": "D 8123 ABC"})
    await gate.until("CHECKLIST")

    rejected = await gate.post("checklist", {"apd_ok": False, "qty_ok": True})  # no APD
    await gate.post("leave")

    assert (rejected["state"], rejected["barrier"]) == ("REJECTED", "closed")
    async with gate.db() as s:
        attempt = await s.scalar(select(m.Attempt))
        visit = await s.scalar(select(m.Visit))
    assert attempt is not None and (attempt.outcome, visit) == ("REJECTED", None)


async def test_the_lane_refuses_what_does_not_fit_its_state(gate: Gate) -> None:
    lanes = (await gate.http.get("/api/lanes")).json()
    short = await gate.http.post(
        "/api/lanes/IN-1/override", json={"action": "reject", "reason": "no"}
    )
    idle = await gate.http.post(
        "/api/lanes/IN-1/override", json={"action": "reject", "reason": "tidak ada apa-apa"}
    )
    checklist = await gate.http.post("/api/lanes/IN-1/checklist", json={"apd_ok": True})
    unknown = await gate.http.get("/api/lanes/XX-9")

    assert [lane["id"] for lane in lanes] == ["IN-1"]  # the OUT lane comes with gate-out
    assert short.status_code == 422  # an override says why, in at least 10 characters
    assert (idle.status_code, idle.json()["detail"]["reason"]) == (409, "NOT_IN_HOLD")
    assert (checklist.status_code, checklist.json()["detail"]["reason"]) == (
        409,
        "NOT_AT_CHECKLIST",
    )
    assert (unknown.status_code, unknown.json()["detail"]["reason"]) == (404, "UNKNOWN_LANE")

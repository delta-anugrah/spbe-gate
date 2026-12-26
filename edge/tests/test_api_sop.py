# ruff: noqa: F811 (gate is the fixture imported below)
"""SOP-OPS-002 over the edge API: only a signed-in staff answers a HOLD (each HOLD a Ketidaksesuaian
row), the barrier's moves with their basis, an owner vehicle, a skid tank leaving on its BAST."""

import uuid
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import select
from test_api_lanes import (  # noqa: F401 (gate is a fixture)
    SKID_TAG,
    Gate,
    at_out,
    gate,
    inside,
    through_in,
)

from spbe_edge.db import models as m

OWNER_TAG = "E28011700000020A1B2C3D99"


async def switch_on(gate: Gate, *keys: str) -> None:
    async with gate.db() as s, s.begin():
        for key in keys:
            await s.merge(m.GateSetting(key=key, enabled=True))


async def staff(gate: Gate, code: str, role: str) -> uuid.UUID:
    async with gate.db() as s, s.begin():
        user = m.User(code=code, name="Nama", role=role, pin_hash="x")
        s.add(user)
    return user.id


async def decide(gate: Gate, who: uuid.UUID, lane: str = "IN-1") -> int:
    r = await gate.http.post(
        f"/api/v1/lanes/{lane}/override",
        json={"action": "allow", "reason": "plat beda, sudah dicek manager"},
        headers={"x-staff-id": str(who)},
    )
    return r.status_code


async def test_the_gate_keeper_answers_a_hold_and_its_decision_is_kept(gate: Gate) -> None:
    await switch_on(gate, "manager_hold")  # an old row: the gate keeper still decides (0022)
    manager = await staff(gate, "GK-102", "GATE_KEEPER")
    await gate.post("arrive")
    await gate.post("rfid", {"epc": SKID_TAG})
    await gate.post("plate", {"plate": "D 8123 ABC"})  # the agent truck's plate: a swapped tag
    held = await gate.until("HOLD")

    refused = await decide(gate, uuid.uuid4())  # nobody signed in
    allowed = await decide(gate, manager)

    assert (held["hold"], held["manager_hold"], held["sop"]) == ("PLATE_RFID_MISMATCH", True, True)
    assert held["checklist"][0]["mark"] == "fail"
    assert (refused, allowed) == (403, 200)
    lane = (await gate.http.get("/api/v1/lanes/IN-1")).json()
    assert lane["checklist"][0] == {"key": "identity", "mark": "override", "by": "GK-102 Nama"}
    async with gate.db() as s:
        row = await s.scalar(select(m.Nonconformity))
    assert row is not None
    assert (row.check_code, row.gate, row.reported_to) == (
        "PLATE_RFID_MISMATCH",
        "IN",
        "Manager SPBE",
    )
    assert (row.decision, row.decided_by_code, row.decided_by_name) == ("ALLOW", "GK-102", "Nama")


async def test_without_the_switch_the_gate_keeper_still_answers(gate: Gate) -> None:
    keeper = await staff(gate, "GK-101", "GATE_KEEPER")
    await gate.post("arrive")
    await gate.post("rfid", {"epc": SKID_TAG})
    await gate.post("plate", {"plate": "D 8123 ABC"})
    held = await gate.until("HOLD")

    assert (held["sop"], held["checklist"] != []) == (False, True)
    assert await decide(gate, keeper) == 200


async def owner_vehicle(gate: Gate) -> uuid.UUID:
    async with gate.db() as s, s.begin():
        company = await s.scalar(select(m.Company.id).limit(1))
        assert company is not None
        v = m.Vehicle(plate_display="D 1 SPB", plate_key="D1SPB", type="OWNER", company_id=company)
        s.add(v)
        await s.flush()
        s.add(m.RfidTag(epc=OWNER_TAG, vehicle_id=v.id))
    return v.id


async def test_an_owner_vehicle_comes_in_without_a_document_and_the_barrier_is_logged(
    gate: Gate,
) -> None:
    await owner_vehicle(gate)
    await gate.post("arrive")
    await gate.post("rfid", {"epc": OWNER_TAG})
    await gate.post("plate", {"plate": "D 1 SPB"})
    asked = await gate.until("CHECKLIST")  # no enrolled crew: the face flagged in warn mode
    passing = await gate.post("checklist", {"apd_ok": True, "notes": "tanpa dokumen"})
    await gate.post("leave")

    assert (asked["cargo_check"], "NO_ENROLLED_CREW" in asked["flags"]) == (False, True)
    assert (passing["state"], passing["flow"], passing["barrier"]) == ("PASSING", "OWNER", "open")
    async with gate.db() as s:
        visit = await s.scalar(select(m.Visit))
        moves = list(
            await s.scalars(
                select(m.GateEvent.payload)
                .where(m.GateEvent.type == "BARRIER")
                .order_by(m.GateEvent.ts)
            )
        )
    assert visit is not None and visit.flow == "OWNER"
    assert moves == [{"action": "open", "basis": "AUTO"}, {"action": "close", "basis": "AUTO"}]
    preview = await gate.http.get(f"/api/v1/receipts/{visit.id}")
    printed = await gate.http.post(f"/api/v1/receipts/{visit.id}/print")  # no USB printer here
    assert preview.status_code == 200 and "Plat       : D 1 SPB" in preview.json()["lines"]
    assert (printed.status_code, printed.json()["detail"]) == (503, {"reason": "NO_PRINTER"})


async def test_a_skid_tank_waits_for_its_bast_then_leaves(gate: Gate) -> None:
    await switch_on(gate, "sop_exit")
    visit_id = await through_in(gate, SKID_TAG, "B 9123 KXA", {"seal_ok": True})
    waiting = await at_out(gate, SKID_TAG, "B 9123 KXA", "EXIT_CHECK")
    async with gate.db() as s, s.begin():
        visit = await s.get(m.Visit, visit_id)
        assert visit is not None
        visit.bast_number, visit.bast_kg = "BAST-1", Decimal("14950")
        visit.bast_by_name, visit.bast_manual = "ADM-001 Rina", True
        visit.bast_recorded_at = datetime.now(UTC)
    passing = await gate.post("refresh", lane="OUT-1")

    marks = [(r["key"], r["mark"]) for r in waiting["checklist"]]
    assert marks == [("identity", "ok"), ("visit", "ok"), ("bast", "wait"), ("barrier", "wait")]
    assert (passing["state"], passing["barrier"]) == ("PASSING", "open")
    assert {"key": "bast", "mark": "manual", "by": "ADM-001 Rina"} in passing["checklist"]
    assert await inside(gate) == []
    async with gate.db() as s:
        assert await s.scalar(select(m.Transaction)) is None  # the GR is the cloud's, from bast_kg

"""The outbox (SPEC-SYNC-BPT): every write to the nine contract tables leaves one outbox row in the
bpt contract's `data` shape, written by DB triggers in the same transaction as the row itself."""

import asyncio
import json
import uuid
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import jsonschema
import pytest
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from spbe_edge.db import models as m
from spbe_edge.sim.scenario import Played

SCHEMA = json.loads((Path(__file__).parent / "fixtures" / "spbe-kirim-v1.json").read_text())
EXCLUDED = {
    "face_templates",
    "embedding_enc",
    "frame_ref",
    "photo_ref",
    "photo_refs",
    "signature_ref",
    "license_no",
    "agent_rep_name",
    "pin_hash",
    "payload",
    "notes",
}
# table -> contract jenis (the hand-off of Task 4 keeps the same map in spbe_edge/serah.py)
JENIS = {
    "visits": "visit",
    "transactions": "transaksi",
    "overrides": "override",
    "unloading_params": "bongkar",
    "qc_samplings": "qc",
    "vehicles": "kendaraan",
    "companies": "perusahaan",
    "documents": "dokumen",
    "crews": "awak",
}
CONTRACT_ORDER = [
    "companies",
    "vehicles",
    "crews",
    "documents",
    "visits",
    "transactions",
    "overrides",
    "unloading_params",
    "qc_samplings",
]
T0 = datetime(2026, 11, 4, 3, 0, tzinfo=UTC)
Sessions = async_sessionmaker[AsyncSession]


def valid(jenis: str, data: dict[str, Any]) -> None:
    """One item through the contract's schema (Draft202012Validator, the $defs of the file)."""
    event_id = "019a8f3e-7c11-7a2b-9d1e-3f5a6b7c8d90"
    item = {"event_id": event_id, "seq": 1, "jenis": jenis, "data": data}
    jsonschema.Draft202012Validator(SCHEMA).validate({"versi": 1, "kejadian": [item]})


async def sent(s: AsyncSession, kind: str, row_id: uuid.UUID) -> list[m.Outbox]:
    """The outbox rows of one row, oldest seq first."""
    rows = await s.scalars(
        select(m.Outbox)
        .where(m.Outbox.kind == kind, m.Outbox.payload["id"].astext == str(row_id))
        .order_by(m.Outbox.seq)
    )
    return list(rows)


async def newest(s: AsyncSession, kind: str, row_id: uuid.UUID) -> dict[str, Any]:
    rows = await sent(s, kind, row_id)
    assert rows, f"no outbox row for {kind} {row_id}"
    return rows[-1].payload


async def operations(s: AsyncSession) -> dict[str, Any]:
    """One row of each operational table, an attempt first, all in the caller's transaction."""
    lane = await s.scalar(select(m.Lane).where(m.Lane.code == "IN-1"))
    vehicle = await s.scalar(select(m.Vehicle).where(m.Vehicle.plate_key == "B9123KXA"))
    doc = await s.scalar(select(m.Document).where(m.Document.type == "SPA"))
    crew = await s.scalar(select(m.Crew).where(m.Crew.code == "AMT-001"))
    assert lane and vehicle and doc and crew
    user = m.User(
        code="GK-001", name="Gate", role="GATE_KEEPER", site_id=lane.site_id, pin_hash="x"
    )
    attempt = m.Attempt(lane_id=lane.id, started_at=T0, vehicle_id=vehicle.id)
    s.add_all([user, attempt])
    await s.flush()
    visit = m.Visit(
        site_id=lane.site_id,
        flow="RECEIVING",
        vehicle_id=vehicle.id,
        crew_id=crew.id,
        document_id=doc.id,
        in_attempt_id=attempt.id,
        gate_in_at=T0,
        state="IN_SITE",
        flags=["PLATE_MANUAL"],
    )
    s.add(visit)
    await s.flush()
    rows = {
        "visit": visit,
        "transaction": m.Transaction(
            visit_id=visit.id,
            kind="GR",
            document_id=doc.id,
            qty=Decimal("15000"),
            uom="KG",
            qty_document=Decimal("15000"),
            variance=Decimal("0"),
        ),
        "override": m.Override(
            attempt_id=attempt.id,
            user_id=user.id,
            hold_code="PLATE_MISMATCH",
            action="ALLOW",
            reason="Plat terbaca salah, tag RFID cocok",
            photo_ref="x.jpg",
        ),
        "unloading": m.UnloadingParam(
            visit_id=visit.id,
            phase="START",
            level_pct=12.5,
            pressure_kgcm2=8.0,
            temp_c=30.0,
            source="MANUAL",
            user_id=user.id,
            ts=T0,
        ),
        "qc": m.QcSampling(
            visit_id=visit.id,
            samples=[{"weight_kg": 3.0, "leak_ok": True}],
            agent_rep_name="Budi",
            signature_ref="s.png",
            user_id=user.id,
        ),
    }
    s.add_all([r for k, r in rows.items() if k != "visit"])
    await s.flush()
    return rows


async def test_seed_rows_reach_the_outbox_in_contract_shape(db: Sessions) -> None:
    async with db() as s:
        rows = list(await s.scalars(select(m.Outbox)))

    assert {r.kind for r in rows} == {"companies", "vehicles", "crews", "documents"}
    for r in rows:
        valid(JENIS[r.kind], r.payload)
        assert EXCLUDED.isdisjoint(r.payload)
        assert str(r.event_id)[14] == "7"  # UUIDv7
        if r.kind == "crews":
            assert "name" not in r.payload


async def test_each_kind_matches_the_contract(db: Sessions) -> None:
    async with db() as s, s.begin():
        rows = await operations(s)
        got = {
            "visits": await newest(s, "visits", rows["visit"].id),
            "transactions": await newest(s, "transactions", rows["transaction"].id),
            "overrides": await newest(s, "overrides", rows["override"].id),
            "unloading_params": await newest(s, "unloading_params", rows["unloading"].id),
            "qc_samplings": await newest(s, "qc_samplings", rows["qc"].id),
        }
        doc = await s.scalar(select(m.Document).where(m.Document.type == "SPA"))
    assert doc is not None

    for kind, payload in got.items():
        valid(JENIS[kind], payload)
        assert EXCLUDED.isdisjoint(payload)
    assert got["overrides"]["lane_code"] == "IN-1"
    assert got["overrides"]["user_code"] == "GK-001"
    assert got["overrides"]["plate"] == "B 9123 KXA"
    assert got["visits"]["plate"] == "B 9123 KXA"
    assert got["visits"]["company_code"] == "TRP-001"
    assert got["visits"]["document_number"] == doc.number
    assert got["visits"]["crew_code"] == "AMT-001"
    assert got["transactions"]["document_number"] == doc.number
    assert isinstance(got["transactions"]["qty"], str)
    assert Decimal(got["transactions"]["qty"]) == Decimal("15000")
    assert got["qc_samplings"]["samples"] == [{"weight_kg": 3.0, "leak_ok": True}]


async def test_seq_increases(db: Sessions) -> None:
    seqs: list[int] = []
    for name in ("Satu", "Dua", "Tiga"):
        async with db() as s, s.begin():
            company = await s.scalar(select(m.Company).where(m.Company.code == "TRP-001"))
            assert company is not None
            company.name = name
        async with db() as s:
            top = await s.scalar(select(func.max(m.Outbox.seq)))
        assert top is not None
        seqs.append(top)

    assert seqs == sorted(set(seqs))


async def test_updated_at_is_clock_time(db: Sessions) -> None:
    async with db() as s, s.begin():
        company = await s.scalar(select(m.Company).where(m.Company.code == "TRP-001"))
        assert company is not None
        company.name = "Satu"
        await s.flush()
        await asyncio.sleep(0.01)
        company.name = "Dua"
        await s.flush()
        started = await s.scalar(select(func.now()))
        rows = await sent(s, "companies", company.id)

    first, second = (datetime.fromisoformat(r.payload["updated_at"]) for r in rows[-2:])
    assert started is not None
    assert first < second and second > started


async def test_only_contract_kinds_reach_the_outbox(run_scenario: Played, db: Sessions) -> None:
    await run_scenario(Path(__file__).parent / "scenarios" / "receiving_happy.yaml")

    async with db() as s:
        kinds = list(await s.scalars(select(m.Outbox.kind)))
        visit = await s.scalar(select(m.Visit))
        assert visit is not None
        visits = await sent(s, "visits", visit.id)
    assert set(kinds) <= set(CONTRACT_ORDER)
    assert kinds.count("visits") == 1 and len(visits) == 1


async def test_fill_enqueues_every_row_in_contract_order(db: Sessions) -> None:
    async with db() as s, s.begin():
        rows = await operations(s)
        vehicle = await s.get(m.Vehicle, rows["visit"].vehicle_id)
        assert vehicle is not None
        vehicle.deleted_at = T0  # a soft-deleted row is enqueued too

    async with db() as s, s.begin():
        await s.execute(text("TRUNCATE outbox"))
        await s.execute(text("SELECT outbox_isi_awal()"))

    async with db() as s:
        kinds = list(await s.scalars(select(m.Outbox.kind).order_by(m.Outbox.seq)))
        counts = {
            k: await s.scalar(text(f"SELECT count(*) FROM {k}")) for k in CONTRACT_ORDER
        }
    assert len(kinds) == sum(counts.values())
    assert {k: kinds.count(k) for k in CONTRACT_ORDER} == counts
    walk = [CONTRACT_ORDER.index(k) for k in kinds]
    assert walk == sorted(walk)


async def test_no_row_no_event(db: Sessions) -> None:
    async with db() as s:
        before = await s.scalar(select(func.count()).select_from(m.Outbox))

    with pytest.raises(RuntimeError):
        async with db() as s, s.begin():
            s.add(m.Company(code="NEW-001", name="PT Baru", kind="AGENT"))
            await s.flush()
            raise RuntimeError("the change fails")

    async with db() as s:
        assert await s.scalar(select(func.count()).select_from(m.Outbox)) == before


async def test_amounts_go_out_exact(db: Sessions) -> None:
    async with db() as s, s.begin():
        doc = await s.scalar(select(m.Document).where(m.Document.type == "SPA"))
        assert doc is not None
        doc.erp_ref = "ERP-1"
        await s.flush()
        payload = await newest(s, "documents", doc.id)

    assert payload["erp_ref"] == "ERP-1"
    assert isinstance(payload["qty"], str) and Decimal(payload["qty"]) == Decimal("15000")

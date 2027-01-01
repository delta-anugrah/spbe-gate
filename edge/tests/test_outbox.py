"""The outbox (SPEC-SYNC-BPT): every write to the five contract tables leaves one outbox row in the
bpt contract's `data` shape, written by DB triggers in the same transaction as the row itself. Since
migration 0004 transactions and the proses records stay on the PC; a visit carries its crew's name
as `driver_name`. Crews (jenis awak) go up again since 0028, with their name and no licence;
since 0040 also with whether this PC has their face."""

import asyncio
import uuid
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from helpers import BERHENTI, JENIS, valid
from sqlalchemy import func, select, text
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from spbe_edge.db import models as m
from spbe_edge.sim.scenario import Played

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
CONTRACT_ORDER = ["companies", "vehicles", "crews", "documents", "visits", "overrides"]
T0 = datetime(2026, 11, 4, 3, 0, tzinfo=UTC)
Sessions = async_sessionmaker[AsyncSession]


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


async def test_each_kind_matches_the_contract(db: Sessions) -> None:
    async with db() as s, s.begin():
        rows = await operations(s)
        got = {
            "visits": await newest(s, "visits", rows["visit"].id),
            "overrides": await newest(s, "overrides", rows["override"].id),
        }
        doc = await s.scalar(select(m.Document).where(m.Document.type == "SPA"))
        crew = await s.get(m.Crew, rows["visit"].crew_id)
    assert doc is not None and crew is not None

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
    assert got["visits"]["driver_name"] == crew.name  # the crew's name, nothing else of the crew


async def test_transactions_and_proses_records_stay_on_the_pc(db: Sessions) -> None:
    async with db() as s, s.begin():
        rows = await operations(s)
        kinds = set(await s.scalars(select(m.Outbox.kind)))
        pairs = (("transaction", "transactions"), ("unloading", "unloading_params"))
        for key, table in (*pairs, ("qc", "qc_samplings")):
            assert await sent(s, table, rows[key].id) == []

    assert kinds.isdisjoint(BERHENTI)
    assert kinds <= set(JENIS)


async def test_a_crew_goes_up_with_its_name_never_its_licence_or_face(db: Sessions) -> None:
    async with db() as s, s.begin():
        crew = await s.scalar(select(m.Crew).where(m.Crew.code == "AMT-001"))
        assert crew is not None
        crew.license_no = "3201234567890123"  # an edit: a new version, still no licence number
        crew.name = "Budi <Santoso>"
        await s.flush()
        payload = await newest(s, "crews", crew.id)
        crew.deleted_at = T0  # deactivated: the cloud hears of it too
        await s.flush()
        gone = await newest(s, "crews", crew.id)

    valid("awak", payload)
    assert EXCLUDED.isdisjoint(payload)
    assert (payload["name"], payload["code"], payload["role"]) == ("Budi Santoso", "AMT-001", "AMT")
    assert gone["deleted_at"] is not None


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("Budi <b>Santoso</b>", "Budi bSantoso/b"),  # the cloud refuses < and > (teks-tidak-aman)
        ("Ani\tWati ", "AniWati"),
        ("  Ujang Ma'ruf & Co  ", "Ujang Ma'ruf & Co"),  # quotes and & pass the cloud
        ("A" * 120, "A" * 100),  # the cloud takes 1..100 characters
        ("<>", None),  # nothing left: null, never an empty string the cloud refuses
    ],
)
async def test_driver_name_goes_out_in_the_clouds_text_rules(
    db: Sessions, name: str, expected: str | None
) -> None:
    async with db() as s, s.begin():
        rows = await operations(s)
        crew = await s.get(m.Crew, rows["visit"].crew_id)
        assert crew is not None
        crew.name = name  # a name stored before the edge's form checks, or straight in the database
        rows["visit"].state = "COMPLETED"
        await s.flush()
        payload = await newest(s, "visits", rows["visit"].id)

    assert payload["driver_name"] == expected
    valid("visit", payload)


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
        counts = {k: await s.scalar(text(f"SELECT count(*) FROM {k}")) for k in CONTRACT_ORDER}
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


@pytest.mark.parametrize("table", CONTRACT_ORDER)
async def test_a_hard_delete_of_a_contract_row_is_refused(db: Sessions, table: str) -> None:
    """Migration 0008: rows go away by deleted_at, so the cloud always hears of it."""
    with pytest.raises(DBAPIError, match="hard delete"):
        async with db() as s, s.begin():
            await s.execute(text(f"DELETE FROM {table}"))  # noqa: S608 (table from a fixed list)


async def test_an_unsent_row_of_another_kind_is_refused(db: Sessions) -> None:
    """Migration 0008: a wrong kind fails when written, not later as 503 OUTBOX_KIND."""
    with pytest.raises(IntegrityError):
        async with db() as s, s.begin():
            s.add(m.Outbox(kind="transactions", payload={}))
    async with db() as s, s.begin():  # a sent row of a retired kind (0004) may stay
        s.add(m.Outbox(kind="transactions", payload={}, sent_at=T0))

from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from spbe_edge.db import models as m
from spbe_edge.db import repo
from spbe_edge.db.seed import load_seed_file
from spbe_edge.vision.face.crypto import decrypt_template

Sessions = async_sessionmaker[AsyncSession]
NOW = datetime(2026, 11, 3, 2, 10, tzinfo=UTC)
SEED = Path(__file__).parent / "fixtures" / "seed_basic.yaml"


async def _vehicle(s: AsyncSession, plate_key: str) -> m.Vehicle:
    v = await repo.vehicle_by_plate_key(s, plate_key)
    assert v is not None
    return v


async def test_vehicle_by_epc_resolves_active_tag_only(db: Sessions) -> None:
    async with db() as s:
        v = await repo.vehicle_by_epc(s, "E28011700000020A1B2C3D01")
        assert v is not None and v.plate_display == "B 9123 KXA"
        assert await repo.vehicle_by_epc(s, "E280UNKNOWN") is None

    async with db() as s, s.begin():
        tag = await s.scalar(select(m.RfidTag).where(m.RfidTag.epc == "E28011700000020A1B2C3D01"))
        assert tag is not None
        tag.status = "REVOKED"
    async with db() as s:
        assert await repo.vehicle_by_epc(s, "E28011700000020A1B2C3D01") is None


async def test_blocked_vehicle_does_not_resolve(db: Sessions) -> None:
    async with db() as s, s.begin():
        (await _vehicle(s, "D8123ABC")).status = "BLOCKED"
    async with db() as s:
        assert await repo.vehicle_by_plate_key(s, "D8123ABC") is None
        assert await repo.vehicle_by_epc(s, "E28011700000020A1B2C3D11") is None


async def test_skid_tank_gets_its_open_spa_only_while_valid(db: Sessions) -> None:
    async with db() as s:
        site = await repo.site_by_code(s, "SPBE-DEMO")
        assert site is not None
        tank = await _vehicle(s, "B9123KXA")

        docs = await repo.active_documents(s, site_id=site.id, vehicle=tank, now=NOW)
        assert [d.number for d in docs] == ["SPA-2026-000123"]

        later = datetime(2026, 12, 1, tzinfo=UTC)
        assert await repo.active_documents(s, site_id=site.id, vehicle=tank, now=later) == []

        other_tank = await _vehicle(s, "B9124KXA")
        assert await repo.active_documents(s, site_id=site.id, vehicle=other_tank, now=NOW) == []


async def test_agent_truck_gets_its_agents_open_lo(db: Sessions) -> None:
    async with db() as s:
        site = await repo.site_by_code(s, "SPBE-DEMO")
        assert site is not None
        truck = await _vehicle(s, "D8124ABC")

        docs = await repo.active_documents(s, site_id=site.id, vehicle=truck, now=NOW)
        assert [d.number for d in docs] == ["LO-2026-000456"]

    async with db() as s, s.begin():
        lo = await s.scalar(select(m.Document).where(m.Document.number == "LO-2026-000456"))
        assert lo is not None
        lo.status = "IN_USE"  # already taken by another truck
    async with db() as s:
        assert await repo.active_documents(s, site_id=site.id, vehicle=truck, now=NOW) == []


async def test_receiving_candidates_are_active_amts_of_vehicle_or_transporter(db: Sessions) -> None:
    async with db() as s:
        tank = await _vehicle(s, "B9123KXA")
        assert {c.code for c in await repo.candidate_crews(s, vehicle=tank)} == {
            "AMT-001",
            "AMT-002",
        }

    async with db() as s, s.begin():
        amt2 = await s.scalar(select(m.Crew).where(m.Crew.code == "AMT-002"))
        assert amt2 is not None
        amt2.status = "INACTIVE"
    async with db() as s:
        tank = await _vehicle(s, "B9123KXA")
        assert {c.code for c in await repo.candidate_crews(s, vehicle=tank)} == {"AMT-001"}


async def test_amt_linked_to_vehicle_counts_even_from_another_transporter(db: Sessions) -> None:
    async with db() as s, s.begin():
        other = m.Company(code="TRP-009", name="PT Lain", kind="TRANSPORTER")
        s.add(other)
        await s.flush()
        outsider = m.Crew(code="AMT-009", name="Outsider", role="AMT", company_id=other.id)
        s.add(outsider)
        await s.flush()
        tank = await _vehicle(s, "B9124KXA")
        s.add(m.CrewVehicleLink(crew_id=outsider.id, vehicle_id=tank.id))
    async with db() as s:
        tank = await _vehicle(s, "B9124KXA")
        codes = {c.code for c in await repo.candidate_crews(s, vehicle=tank)}
        assert codes == {"AMT-001", "AMT-002", "AMT-009"}


async def test_any_driver_of_the_agent_may_drive_any_of_its_trucks(db: Sessions) -> None:
    """OQ #5 (meeting 2026-12-13): a driver belongs to the truck's agent, not to one truck."""
    async with db() as s, s.begin():
        other = m.Company(code="AGT-009", name="PT Agen Lain", kind="AGENT")
        s.add(other)
        await s.flush()
        s.add(m.Crew(code="DRV-009", name="Driver Lain", role="DRIVER", company_id=other.id))
    async with db() as s:
        for plate in ("D8123ABC", "D8124ABC"):
            truck = await _vehicle(s, plate)
            codes = {c.code for c in await repo.candidate_crews(s, vehicle=truck)}
            assert codes == {"DRV-001", "DRV-002"}, plate


async def test_open_visit_returns_only_in_site_visit(db: Sessions) -> None:
    async with db() as s, s.begin():
        site = await repo.site_by_code(s, "SPBE-DEMO")
        lane = await repo.lane_by_code(s, "SPBE-DEMO", "IN-1")
        assert site is not None and lane is not None
        tank = await _vehicle(s, "B9123KXA")
        assert await repo.open_visit(s, tank.id) is None

        attempt = m.Attempt(lane_id=lane.id, started_at=NOW, vehicle_id=tank.id)
        s.add(attempt)
        await s.flush()
        visit = m.Visit(
            site_id=site.id,
            flow="RECEIVING",
            vehicle_id=tank.id,
            in_attempt_id=attempt.id,
            gate_in_at=NOW,
            state="IN_SITE",
        )
        s.add(visit)
        await s.flush()
        assert await repo.open_visit(s, tank.id) == visit

        visit.state = "COMPLETED"
        await s.flush()
        assert await repo.open_visit(s, tank.id) is None


async def test_seed_reload_is_idempotent_and_templates_decrypt(
    db: Sessions, face_key: bytes
) -> None:
    async def counts(s: AsyncSession) -> dict[str, int]:
        tables = [m.Site, m.Lane, m.Company, m.Vehicle, m.RfidTag, m.Crew, m.CrewVehicleLink]
        tables += [m.SiteCompanyLink, m.Document, m.FaceTemplate]
        return {
            t.__tablename__: await s.scalar(select(func.count()).select_from(t)) or 0
            for t in tables
        }

    async with db() as s:
        before = await counts(s)
    async with db() as s, s.begin():
        await load_seed_file(s, SEED, face_key=face_key)
    async with db() as s:
        assert await counts(s) == before
        assert before["vehicles"] == 4 and before["crews"] == 4 and before["face_templates"] > 0
        template = await s.scalar(select(m.FaceTemplate).limit(1))
        assert template is not None
        assert len(decrypt_template(template.embedding_enc, face_key, template.crew_id)) == 128 * 4

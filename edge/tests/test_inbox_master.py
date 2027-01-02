"""POST /v1/inbox/master: MOR master data pulled from the cloud by agen-lokasi is stored here.
A cloud row that brings a key a gate-made row holds takes that row over; writes queue no outbox."""

import secrets
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import httpx
import pytest
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from spbe_edge.config import EvidenceConfig
from spbe_edge.db import models as m
from spbe_edge.db.repo import vehicle_by_epc
from spbe_edge.serah import create_serah_app

Sessions = async_sessionmaker[AsyncSession]
TOKEN = secrets.token_hex(32)
AUTH = {"Authorization": f"Bearer {TOKEN}"}
T0 = datetime(2026, 12, 18, 3, 0, tzinfo=UTC)
SEED_EPC = "E28011700000020A1B2C3D01"  # B 9123 KXA's tag in the seed


@pytest.fixture
async def http(db: Sessions, tmp_path: Path) -> AsyncIterator[httpx.AsyncClient]:
    path = tmp_path / "token"
    path.write_text(TOKEN + "\n")
    path.chmod(0o600)
    app = create_serah_app(db, str(path), EvidenceConfig())
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://serah"
    ) as c:
        yield c


def pt(**over: Any) -> dict[str, Any]:
    base = {
        "id": str(uuid.uuid4()),
        "mor": "MOR 3",
        "code": "TAUB",
        "nama": "PT Taub Logistik",
        "kind": "TRANSPORTER",
        "status": "ACTIVE",
        "deleted_at": None,
    }
    return base | over


def truk(company: dict[str, Any], **over: Any) -> dict[str, Any]:
    base = {
        "id": str(uuid.uuid4()),
        "mor": "MOR 3",
        "plate_display": "D 1234 XY",
        "plate_key": "D1234XY",
        "type": "SKID_TANK",
        "company_id": company["id"],
        "company_code": company["code"],
        "company_name": company["nama"],
        "capacity_kg": 15000.0,
        "capacity_cylinders": 0,
        "status": "ACTIVE",
        "deleted_at": None,
    }
    return base | over


def awak(company: dict[str, Any], **over: Any) -> dict[str, Any]:
    base = {
        "id": str(uuid.uuid4()),
        "mor": "MOR 3",
        "nama": "Dedi Kurnia",
        "role": "AMT",
        "company_id": company["id"],
        "company_name": company["nama"],
        "vehicle_id": None,
        "plate": None,
        "status": "ACTIVE",
        "consent_at": "2026-12-17 10:00:00",
        "deleted_at": None,
    }
    return base | over


def tag(vehicle: dict[str, Any] | str, **over: Any) -> dict[str, Any]:
    vid = vehicle if isinstance(vehicle, str) else vehicle["id"]
    base = {
        "id": str(uuid.uuid4()),
        "mor": "MOR 3",
        "vehicle_id": vid,
        "plate": None,
        "tid": "E2801170200012345678ABCD",
        "epc": "AA11BB22CC33DD44EE55FF66",
        "status": "ACTIVE",
        "didaftar_pada": T0.isoformat(),
        "didaftar_oleh": "Tim",
        "perangkat": "pc-spbe-01",
        "pensiun_pada": None,
        "alasan_pensiun": None,
    }
    return base | over


async def kirim(http: httpx.AsyncClient, **rows: Any) -> httpx.Response:
    body: dict[str, Any] = {"mor": "MOR 3", "perusahaan": [], "kendaraan": [], "awak": []}
    body |= {"tag": [], "waktu_server": T0.isoformat()} | rows
    return await http.post("/v1/inbox/master", json=body, headers=AUTH)


async def get(db: Sessions, model: Any, row_id: str | uuid.UUID) -> Any:
    async with db() as s:
        return await s.get(model, uuid.UUID(str(row_id)))


async def outbox_count(db: Sessions) -> int:
    async with db() as s:
        return int(await s.scalar(select(func.count()).select_from(m.Outbox)) or 0)


async def seed_id(db: Sessions, model: Any, col: str, value: str) -> uuid.UUID:
    async with db() as s:
        found = await s.scalar(select(model.id).where(getattr(model, col) == value))
    assert isinstance(found, uuid.UUID)
    return found


async def test_bad_bearer_is_401(http: httpx.AsyncClient) -> None:
    body = {"mor": "MOR 3", "perusahaan": [], "kendaraan": [], "awak": [], "tag": []}
    body |= {"waktu_server": T0.isoformat()}
    r = await http.post(
        "/v1/inbox/master", json=body, headers={"Authorization": "Bearer " + "0" * 64}
    )
    assert r.status_code == 401


async def test_a_page_stores_every_jenis_and_queues_nothing(
    db: Sessions, http: httpx.AsyncClient
) -> None:
    c = pt()
    v = truk(c)
    a = awak(c)
    t = tag(v)
    before = await outbox_count(db)

    r = await kirim(http, perusahaan=[c], kendaraan=[v], awak=[a], tag=[t])

    assert r.status_code == 200
    assert r.json() == {"diterima": {"perusahaan": 1, "kendaraan": 1, "awak": 1, "tag": 1}}
    company = await get(db, m.Company, c["id"])
    assert (company.code, company.name, company.deleted_at) == ("TAUB", "PT Taub Logistik", None)
    vehicle = await get(db, m.Vehicle, v["id"])
    assert (vehicle.plate_key, vehicle.capacity_kg, vehicle.capacity_cylinders) == (
        "D1234XY",
        15000,
        None,
    )
    crew = await get(db, m.Crew, a["id"])
    assert crew.code == "AMT-003"  # after the seed's AMT-001 and AMT-002
    assert crew.consent_at == datetime(2026, 12, 17, 10, tzinfo=ZoneInfo("Asia/Jakarta"))
    async with db() as s:
        found = await vehicle_by_epc(s, t["epc"])
    assert found and str(found.id) == v["id"]  # the gate knows the truck by its tag
    assert await outbox_count(db) == before


async def test_a_later_row_overwrites_and_the_crew_keeps_its_code(
    db: Sessions, http: httpx.AsyncClient
) -> None:
    c = pt()
    v = truk(c)
    a = awak(c)
    await kirim(http, perusahaan=[c], kendaraan=[v], awak=[a])

    r = await kirim(
        http,
        perusahaan=[c | {"nama": "PT Taub Baru"}],
        kendaraan=[v | {"plate_display": "D 1234 XZ", "plate_key": "D1234XZ"}],
        awak=[a | {"nama": "Dedi K."}],
    )

    assert r.status_code == 200
    assert (await get(db, m.Company, c["id"])).name == "PT Taub Baru"
    assert (await get(db, m.Vehicle, v["id"])).plate_key == "D1234XZ"
    crew = await get(db, m.Crew, a["id"])
    assert (crew.name, crew.code) == ("Dedi K.", "AMT-003")


async def test_an_empty_consent_from_the_cloud_keeps_the_one_given_at_the_gate(
    db: Sessions, http: httpx.AsyncClient
) -> None:
    c = pt()
    a = awak(c, consent_at=None)
    await kirim(http, perusahaan=[c], awak=[a])
    async with db() as s, s.begin():
        await s.execute(update(m.Crew).where(m.Crew.id == uuid.UUID(a["id"])).values(consent_at=T0))

    await kirim(http, awak=[a | {"nama": "Dedi K."}])

    crew = await get(db, m.Crew, a["id"])
    assert (crew.name, crew.consent_at) == ("Dedi K.", T0)

    await kirim(http, awak=[a | {"consent_at": "2026-12-20 10:00:00"}])
    later = datetime(2026, 12, 20, 10, tzinfo=ZoneInfo("Asia/Jakarta"))
    assert (await get(db, m.Crew, a["id"])).consent_at == later  # a date from the cloud still wins


async def test_plates_that_change_hands_in_one_page_leave_every_truck_its_own_tag(
    db: Sessions, http: httpx.AsyncClient
) -> None:
    c = pt()
    a = truk(c, plate_display="D 1 AA", plate_key="D1AA")
    b = truk(c, plate_display="D 2 BB", plate_key="D2BB")
    tag_a, tag_b = tag(a), tag(b, epc="BB11BB22CC33DD44EE55FF66")
    await kirim(http, perusahaan=[c], kendaraan=[a, b], tag=[tag_a, tag_b])

    queued = await outbox_count(db)
    # a third truck on a plate its holder leaves later in the same page, and so on
    new = truk(c, plate_display="D 1 AA", plate_key="D1AA")
    moved = a | {"plate_display": "D 2 BB", "plate_key": "D2BB"}
    r = await kirim(
        http, kendaraan=[new, moved, b | {"plate_display": "D 3 CC", "plate_key": "D3CC"}]
    )

    assert r.status_code == 200
    async with db() as s:
        for t, truck, key in ((tag_a, a, "D2BB"), (tag_b, b, "D3CC")):
            found = await vehicle_by_epc(s, t["epc"])
            assert found and (str(found.id), found.plate_key) == (truck["id"], key)
    assert (await get(db, m.Vehicle, new["id"])).plate_key == "D1AA"
    assert await outbox_count(db) == queued

    # a true swap
    swap = [b | {"plate_key": "D2BB"}, moved | {"plate_key": "D3CC"}]
    assert (await kirim(http, kendaraan=swap)).status_code == 200
    assert (await get(db, m.Vehicle, a["id"])).plate_key == "D3CC"
    assert (await get(db, m.Vehicle, b["id"])).plate_key == "D2BB"
    assert (await get(db, m.Vehicle, a["id"])).deleted_at is None


async def test_deactivations_are_stored_not_dropped(db: Sessions, http: httpx.AsyncClient) -> None:
    c = pt()
    v = truk(c)
    a = awak(c)
    t = tag(v)
    await kirim(http, perusahaan=[c], kendaraan=[v], awak=[a], tag=[t])

    gone = T0.isoformat()
    r = await kirim(
        http,
        perusahaan=[c | {"status": "INACTIVE"}],
        kendaraan=[v | {"status": "BLOCKED"}],
        awak=[a | {"status": "INACTIVE", "deleted_at": gone}],
        tag=[t | {"status": "LOST"}],
    )

    assert r.status_code == 200
    assert (await get(db, m.Company, c["id"])).deleted_at == T0  # INACTIVE: out of use here
    assert (await get(db, m.Vehicle, v["id"])).status == "BLOCKED"
    crew = await get(db, m.Crew, a["id"])
    assert (crew.status, crew.deleted_at) == ("INACTIVE", T0)
    assert (await get(db, m.RfidTag, t["id"])).status == "LOST"
    async with db() as s:
        assert await vehicle_by_epc(s, t["epc"], blocked=True) is None


async def test_a_tag_without_tid_is_stored_confirmed_and_matched_by_epc(
    db: Sessions, http: httpx.AsyncClient
) -> None:
    c = pt()
    v = truk(c)
    t = tag(v, tid=None)  # registered from a gate whose reader gives the EPC only

    assert (await kirim(http, perusahaan=[c], kendaraan=[v], tag=[t])).status_code == 200
    stored = await get(db, m.RfidTag, t["id"])
    assert (stored.epc, stored.status) == (t["epc"], "ACTIVE")
    assert stored.cloud_confirmed_at is not None  # never offered to the one-time upload
    async with db() as s:
        found = await vehicle_by_epc(s, t["epc"])
    assert found and str(found.id) == v["id"]


async def test_a_second_active_tag_keeps_the_first(db: Sessions, http: httpx.AsyncClient) -> None:
    c = pt()
    v = truk(c)
    first = tag(v)
    await kirim(http, perusahaan=[c], kendaraan=[v], tag=[first])
    second = tag(v, epc="AA11BB22CC33DD44EE55FF77", tid=None)

    assert (await kirim(http, tag=[second])).status_code == 200
    async with db() as s:
        for t in (first, second):
            assert (await get(db, m.RfidTag, t["id"])).status == "ACTIVE"
            found = await vehicle_by_epc(s, t["epc"])
            assert found and str(found.id) == v["id"]


async def test_tag_side_is_stored_and_kept_when_absent(
    db: Sessions, http: httpx.AsyncClient
) -> None:
    c = pt()
    v = truk(c)
    sopir = tag(v, sisi="SOPIR")
    await kirim(http, perusahaan=[c], kendaraan=[v], tag=[sopir])
    assert (await get(db, m.RfidTag, sopir["id"])).side == "SOPIR"

    older = {k: x for k, x in sopir.items() if k != "sisi"}  # an older cloud sends no sisi
    assert (await kirim(http, tag=[older])).status_code == 200
    assert (await get(db, m.RfidTag, sopir["id"])).side == "SOPIR"

    assert (await kirim(http, tag=[tag(v, id=sopir["id"], sisi="")])).status_code == 200
    assert (await get(db, m.RfidTag, sopir["id"])).side is None
    assert (await kirim(http, tag=[tag(v, sisi="KIRI")])).status_code == 422


async def test_replaced_tag_is_revoked(db: Sessions, http: httpx.AsyncClient) -> None:
    c = pt()
    v = truk(c)
    t = tag(v, status="REPLACED")

    assert (await kirim(http, perusahaan=[c], kendaraan=[v], tag=[t])).status_code == 200
    assert (await get(db, m.RfidTag, t["id"])).status == "REVOKED"


async def test_unknown_company_gets_a_stub(db: Sessions, http: httpx.AsyncClient) -> None:
    c = pt(code="NEWCO", nama="PT Belum Datang")
    v = truk(c)
    a = awak(c | {"id": str(uuid.uuid4())}, role="DRIVER")

    r = await kirim(http, kendaraan=[v], awak=[a])

    assert r.status_code == 200
    stub = await get(db, m.Company, c["id"])
    assert (stub.code, stub.name, stub.kind) == ("NEWCO", "PT Belum Datang", "TRANSPORTER")
    crew_company = await get(db, m.Company, a["company_id"])
    assert crew_company.kind == "AGENT" and crew_company.code.startswith("CLOUD-")
    assert (await get(db, m.Crew, a["id"])).code == "DRV-003"


async def test_tag_of_a_truck_not_here_is_skipped(db: Sessions, http: httpx.AsyncClient) -> None:
    t = tag(str(uuid.uuid4()))

    r = await kirim(http, tag=[t])

    assert r.status_code == 200 and r.json()["diterima"]["tag"] == 1
    assert await get(db, m.RfidTag, t["id"]) is None


async def test_gate_made_rows_are_kept(db: Sessions, http: httpx.AsyncClient) -> None:
    async def snapshot() -> list[tuple[Any, ...]]:
        async with db() as s:
            rows: list[tuple[Any, ...]] = []
            for model in (m.Company, m.Vehicle, m.Crew, m.RfidTag):
                for r in await s.scalars(select(model).order_by(model.id)):
                    rows.append((r.id, r.updated_at, r.deleted_at))
            return rows

    before = await snapshot()
    c = pt()

    r = await kirim(http, perusahaan=[c], kendaraan=[truk(c)], awak=[awak(c)], tag=[])

    assert r.status_code == 200
    after = await snapshot()
    assert set(before) <= set(after) and len(after) == len(before) + 3  # only the new rows


async def test_cloud_company_takes_over_a_gate_company_with_its_code(
    db: Sessions, http: httpx.AsyncClient
) -> None:
    old = await seed_id(db, m.Company, "code", "TRP-001")
    c = pt(code="TRP-001", nama="PT Trans Gas Nusantara (MOR)")

    r = await kirim(http, perusahaan=[c])

    assert r.status_code == 200
    new = uuid.UUID(c["id"])
    retired = await get(db, m.Company, old)
    assert retired.code.startswith("TRP-001~") and retired.deleted_at is not None
    async with db() as s:
        for model in (m.Vehicle, m.Crew, m.Document):
            q = select(func.count()).select_from(model).where(model.company_id == old)
            assert await s.scalar(q) == 0, model
        q = select(func.count()).select_from(m.Vehicle).where(m.Vehicle.company_id == new)
        assert await s.scalar(q) == 2  # the seed's two skid tanks follow the cloud company
        link = select(func.count()).where(m.SiteCompanyLink.company_id == new)
        assert await s.scalar(link) == 1


async def test_cloud_vehicle_takes_over_and_a_resent_gate_row_stays_retired(
    db: Sessions, http: httpx.AsyncClient
) -> None:
    old = await seed_id(db, m.Vehicle, "plate_key", "B9123KXA")
    trp = await seed_id(db, m.Company, "code", "TRP-001")
    c = pt(id=str(trp), code="TRP-001", nama="PT Trans Gas Nusantara")
    v = truk(c, plate_display="B 9123 KXA", plate_key="B9123KXA")

    assert (await kirim(http, perusahaan=[c], kendaraan=[v])).status_code == 200

    async with db() as s:
        found = await vehicle_by_epc(s, SEED_EPC)
        links = await s.scalar(
            select(func.count()).where(m.CrewVehicleLink.vehicle_id == uuid.UUID(v["id"]))
        )
    assert found and str(found.id) == v["id"]  # the gate-made tag now opens the cloud truck
    assert links == 1
    assert (await get(db, m.Vehicle, old)).plate_key.startswith("B9123KXA~")

    # the cloud still holds the gate-made copy and sends it back: it must not swap the key again
    echo = truk(c, id=str(old), plate_display="B 9123 KXA", plate_key="B9123KXA")
    assert (await kirim(http, kendaraan=[echo])).status_code == 200
    assert (await get(db, m.Vehicle, v["id"])).plate_key == "B9123KXA"
    assert (await get(db, m.Vehicle, old)).deleted_at is not None


async def test_cloud_tag_takes_over_a_gate_tag_with_its_epc(
    db: Sessions, http: httpx.AsyncClient
) -> None:
    old = await seed_id(db, m.RfidTag, "epc", SEED_EPC)
    c = pt()
    v = truk(c)
    t = tag(v, epc=SEED_EPC)

    assert (await kirim(http, perusahaan=[c], kendaraan=[v], tag=[t])).status_code == 200

    retired = await get(db, m.RfidTag, old)
    assert retired.epc.startswith(SEED_EPC + "~") and retired.status == "REVOKED"
    async with db() as s:
        found = await vehicle_by_epc(s, SEED_EPC)
    assert found and str(found.id) == v["id"]


async def test_a_deleted_cloud_row_never_takes_a_live_key(
    db: Sessions, http: httpx.AsyncClient
) -> None:
    old = await seed_id(db, m.Vehicle, "plate_key", "B9123KXA")
    c = pt()
    v = truk(c, plate_key="B9123KXA", deleted_at=T0.isoformat())

    assert (await kirim(http, perusahaan=[c], kendaraan=[v])).status_code == 200

    assert (await get(db, m.Vehicle, old)).plate_key == "B9123KXA"
    parked = await get(db, m.Vehicle, v["id"])
    assert parked.plate_key.startswith("B9123KXA#") and parked.deleted_at == T0


async def test_cloud_crew_code_never_clashes_with_gate_crews(
    db: Sessions, http: httpx.AsyncClient
) -> None:
    c = pt()
    first, second = awak(c), awak(c, nama="Eko")

    assert (await kirim(http, perusahaan=[c], awak=[first, second])).status_code == 200

    codes = [(await get(db, m.Crew, x["id"])).code for x in (first, second)]
    assert codes == ["AMT-003", "AMT-004"]


@pytest.mark.parametrize(
    ("jenis", "bad"),
    [
        ("perusahaan", {"kind": "OTHER"}),
        ("perusahaan", {"code": "TA UB"}),
        ("perusahaan", {"nama": "x" * 141}),
        ("perusahaan", {"nama": "PT\x00X"}),
        ("perusahaan", {"id": "bukan-uuid"}),
        ("kendaraan", {"plate_key": "d1234xy"}),
        ("kendaraan", {"capacity_kg": -1}),
        ("kendaraan", {"status": "INACTIVE"}),
        ("awak", {"role": "PILOT"}),
        ("awak", {"consent_at": "kemarin"}),
        ("tag", {"epc": "not-hex"}),
        ("tag", {"status": "DICURI"}),
    ],
)
async def test_one_bad_row_refuses_the_whole_page(
    db: Sessions, http: httpx.AsyncClient, jenis: str, bad: dict[str, Any]
) -> None:
    c = pt()
    v = truk(c)
    rows: dict[str, list[Any]] = {"perusahaan": [c], "kendaraan": [v], "awak": [awak(c)]}
    rows["tag"] = [tag(v)]
    rows[jenis] = [rows[jenis][0] | bad]

    r = await kirim(http, **rows)

    assert r.status_code == 422 and r.json()["detail"] == {"reason": "INBOX_ROW"}
    assert "PT" not in r.text
    assert await get(db, m.Vehicle, v["id"]) is None  # nothing half-applied


async def test_too_many_rows_is_400(http: httpx.AsyncClient) -> None:
    r = await kirim(http, perusahaan=[pt()] * 300, kendaraan=[{}] * 201)
    assert r.status_code == 400


@pytest.mark.parametrize(
    "bad",
    [
        {"perusahaan": "x"},
        {"waktu_server": "nanti"},
        {"tag": None},
    ],
)
async def test_bad_envelope_is_400(http: httpx.AsyncClient, bad: dict[str, Any]) -> None:
    assert (await kirim(http, **bad)).status_code == 400


async def tablet_register(db: Sessions) -> bool | None:
    async with db() as s:
        return await s.scalar(
            select(m.GateSetting.enabled).where(m.GateSetting.key == m.TABLET_REGISTER)
        )


async def test_setelan_stores_the_clouds_switch_even_on_an_empty_page(
    db: Sessions, http: httpx.AsyncClient
) -> None:
    """Contract C2: every page carries it, so a flip reaches the gate while no data changes."""
    assert await tablet_register(db) is None  # no row: off
    assert (await kirim(http, setelan={"daftar_tablet": True})).status_code == 200
    assert await tablet_register(db) is True
    assert (await kirim(http)).status_code == 200  # an older agent: no setelan, the value stays
    assert await tablet_register(db) is True
    assert (await kirim(http, setelan={"daftar_tablet": False})).status_code == 200
    assert await tablet_register(db) is False


@pytest.mark.parametrize("bad", ["ya", None, [], {"daftar_tablet": "true"}, {"lain": True}])
async def test_a_malformed_setelan_is_ignored_never_refused(
    db: Sessions, http: httpx.AsyncClient, bad: Any
) -> None:
    await kirim(http, setelan={"daftar_tablet": True})
    c = pt()

    r = await kirim(http, perusahaan=[c], setelan=bad)

    assert r.status_code == 200 and await get(db, m.Company, c["id"]) is not None
    assert await tablet_register(db) is True

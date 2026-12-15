"""POST /v1/inbox/documents: SPA/LO pulled from the cloud by agen-lokasi are stored here.
`diterima` counts items received; writes made for the cloud never queue outbox rows."""

import secrets
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx
import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from spbe_edge.db import models as m
from spbe_edge.serah import create_serah_app

Sessions = async_sessionmaker[AsyncSession]
TOKEN = secrets.token_hex(32)
AUTH = {"Authorization": f"Bearer {TOKEN}"}
T0 = datetime(2026, 12, 15, 3, 0, tzinfo=UTC)


@pytest.fixture
async def http(db: Sessions, tmp_path: Path) -> AsyncIterator[httpx.AsyncClient]:
    path = tmp_path / "token"
    path.write_text(TOKEN + "\n")
    path.chmod(0o600)
    app = create_serah_app(db, str(path))
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://serah"
    ) as c:
        yield c


async def company_id(db: Sessions) -> uuid.UUID:
    async with db() as s:
        cid = await s.scalar(select(m.Company.id).where(m.Company.code == "TRP-001"))
    assert cid
    return cid


def item(company: uuid.UUID, **over: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "id": str(uuid.uuid4()),
        "created_at": T0.isoformat(),
        "updated_at": T0.isoformat(),
        "deleted_at": None,
        "type": "SPA",
        "number": "SPA-CLOUD-1",
        "company_id": str(company),
        "vehicle_id": None,
        "qty": "15000",
        "uom": "KG",
        "product": "LPG_BULK",
        "valid_from": T0.isoformat(),
        "valid_to": (T0 + timedelta(days=5)).isoformat(),
        "status": "OPEN",
        "erp_ref": None,
        "source": "CLOUD",
        "created_by_name": "Pertamina",
        "reason": None,
        "cloud_checked": True,
        "conflict": False,
    }
    return base | over


async def kirim(http: httpx.AsyncClient, items: list[dict[str, Any]]) -> httpx.Response:
    body = {"dokumen": items, "waktu_server": T0.isoformat()}
    return await http.post("/v1/inbox/documents", json=body, headers=AUTH)


async def row(db: Sessions, doc_id: str) -> m.Document:
    async with db() as s:
        d = await s.get(m.Document, uuid.UUID(doc_id))
    assert d
    return d


async def outbox_count(db: Sessions) -> int:
    async with db() as s:
        return int(await s.scalar(select(func.count()).select_from(m.Outbox)) or 0)


async def test_insert_keeps_the_cloud_clock_and_queues_nothing(
    db: Sessions, http: httpx.AsyncClient
) -> None:
    it = item(await company_id(db))
    before = await outbox_count(db)

    r = await kirim(http, [it])

    assert r.status_code == 200 and r.json() == {"diterima": 1}
    d = await row(db, it["id"])
    assert (d.source, d.number, d.status, d.cloud_checked) == ("CLOUD", "SPA-CLOUD-1", "OPEN", True)
    assert d.updated_at == T0  # outbox_jam did not stamp now()
    assert await outbox_count(db) == before


async def test_reapply_is_idempotent_and_still_counts(
    db: Sessions, http: httpx.AsyncClient
) -> None:
    it = item(await company_id(db), riwayat=[hist()])

    assert (await kirim(http, [it])).json() == {"diterima": 1}
    assert (await kirim(http, [it])).json() == {"diterima": 1}

    async with db() as s:
        n = await s.scalar(select(func.count()).where(m.Document.id == uuid.UUID(it["id"])))
        edits = await s.scalar(select(func.count()).select_from(m.DocumentEdit))
    assert (n, edits) == (1, 1)


def hist() -> dict[str, Any]:
    return {
        "id": str(uuid.uuid4()),
        "at": T0.isoformat(),
        "by_name": "Pertamina",
        "origin": "CLOUD",
        "reason": "koreksi jumlah",
        "changes": [{"field": "qty", "lama": "1", "baru": "2"}],
    }


async def test_newer_updates_older_and_equal_are_ignored(
    db: Sessions, http: httpx.AsyncClient
) -> None:
    it = item(await company_id(db))
    await kirim(http, [it])

    newer = it | {"updated_at": (T0 + timedelta(hours=1)).isoformat(), "qty": "20000"}
    older = it | {"updated_at": (T0 - timedelta(hours=1)).isoformat(), "qty": "1"}
    await kirim(http, [older])
    assert (await row(db, it["id"])).qty == 15000
    await kirim(http, [newer])
    assert (await row(db, it["id"])).qty == 20000
    await kirim(http, [older])
    assert (await row(db, it["id"])).qty == 20000


@pytest.mark.parametrize("kept", ["IN_USE", "CONSUMED"])
async def test_in_use_is_never_reverted(db: Sessions, http: httpx.AsyncClient, kept: str) -> None:
    it = item(await company_id(db))
    await kirim(http, [it])
    async with db() as s, s.begin():
        d = await s.get(m.Document, uuid.UUID(it["id"]))
        assert d
        d.status = kept

    later = it | {
        "status": "CANCELLED",
        "qty": "99",
        "updated_at": (T0 + timedelta(days=9)).isoformat(),
    }
    assert (await kirim(http, [later])).status_code == 200

    d2 = await row(db, it["id"])
    assert (d2.status, d2.qty) == (kept, 99)


async def test_clash_with_a_gate_row_flags_it_and_queues_the_flag(
    db: Sessions, http: httpx.AsyncClient
) -> None:
    async with db() as s:
        local = await s.scalar(select(m.Document).where(m.Document.number == "SPA-2026-000123"))
    assert local and local.source == "GATE"
    it = item(local.company_id, number=" spa-2026-000123 ")
    before = await outbox_count(db)

    assert (await kirim(http, [it])).status_code == 200

    assert (await row(db, str(local.id))).conflict is True
    assert (await row(db, it["id"])).conflict is False
    assert await outbox_count(db) == before + 1  # only the local flag


async def test_clash_with_a_cloud_row_marks_the_new_item(
    db: Sessions, http: httpx.AsyncClient
) -> None:
    first = item(await company_id(db))
    second = item(await company_id(db), number="spa-cloud-1")
    await kirim(http, [first])

    await kirim(http, [second])

    assert (await row(db, first["id"])).conflict is False
    assert (await row(db, second["id"])).conflict is True


async def test_unknown_company_gets_a_stub_and_unknown_vehicle_is_null(
    db: Sessions, http: httpx.AsyncClient
) -> None:
    cid = uuid.uuid4()
    it = item(
        cid,
        vehicle_id=str(uuid.uuid4()),
        company_code="NEW-1",
        company_name="PT Baru",
    )

    assert (await kirim(http, [it])).status_code == 200

    d = await row(db, it["id"])
    assert d.company_id == cid and d.vehicle_id is None
    async with db() as s:
        c = await s.get(m.Company, cid)
    assert c and (c.code, c.name) == ("NEW-1", "PT Baru")


async def test_empty_page_stamps_docs_pulled_at(db: Sessions, http: httpx.AsyncClient) -> None:
    r = await kirim(http, [])

    assert r.json() == {"diterima": 0}
    async with db() as s:
        st = await s.get(m.SyncState, "docs_pulled_at")
    assert st and st.value


async def test_bad_bearer_is_401(http: httpx.AsyncClient) -> None:
    r = await http.post(
        "/v1/inbox/documents",
        json={"dokumen": [], "waktu_server": T0.isoformat()},
        headers={"Authorization": "Bearer " + "0" * 64},
    )
    assert r.status_code == 401


@pytest.mark.parametrize(
    "bad",
    [
        {"dokumen": "x", "waktu_server": T0.isoformat()},
        {"dokumen": [1], "waktu_server": T0.isoformat()},
        {"dokumen": [], "waktu_server": "nanti"},
        {"dokumen": []},
    ],
)
async def test_bad_body_is_400_and_writes_nothing(
    db: Sessions, http: httpx.AsyncClient, bad: dict[str, Any]
) -> None:
    good = item(await company_id(db))
    r = await http.post("/v1/inbox/documents", json=bad, headers=AUTH)
    assert r.status_code == 400

    broken = good | {"id": "bukan-uuid"}
    r2 = await kirim(http, [good, broken])
    assert r2.status_code == 400
    async with db() as s:
        assert await s.get(m.Document, uuid.UUID(good["id"])) is None


async def test_gate_item_without_a_reason_is_400(db: Sessions, http: httpx.AsyncClient) -> None:
    r = await kirim(http, [item(await company_id(db), source="GATE", reason="pendek")])
    assert r.status_code == 400


async def test_oversized_body_is_413(http: httpx.AsyncClient) -> None:
    r = await http.post("/v1/inbox/documents", content=b"x" * (2 * 1024 * 1024 + 1), headers=AUTH)
    assert r.status_code == 413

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

from spbe_edge.config import EvidenceConfig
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
    app = create_serah_app(db, str(path), EvidenceConfig())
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


async def kirim(http: httpx.AsyncClient, items: list[Any]) -> httpx.Response:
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


async def test_a_document_without_a_quantity_is_stored_as_qty_zero(
    db: Sessions, http: httpx.AsyncClient
) -> None:
    it = item(await company_id(db), qty="0.000")  # "tanpa jumlah", as the cloud sends it

    assert (await kirim(http, [it])).json() == {"diterima": 1}
    assert (await row(db, it["id"])).qty == 0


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


async def test_a_gate_edit_pulled_back_keeps_one_history_row(
    db: Sessions, http: httpx.AsyncClient
) -> None:
    """The cloud names a gate edit's history row by the outbox's edit_id, so the pull matches it."""
    it = item(await company_id(db), source="GATE", reason="Dokumen fisik dari agen")
    assert (await kirim(http, [it])).status_code == 200
    edit = hist() | {"origin": "GATE", "by_name": "Budi"}
    async with db() as s, s.begin():
        s.add(
            m.DocumentEdit(
                id=uuid.UUID(edit["id"]),
                document_id=uuid.UUID(it["id"]),
                at=T0,
                by_name="Budi",
                origin="GATE",
                reason=edit["reason"],
                changes=edit["changes"],
            )
        )

    assert (await kirim(http, [it | {"riwayat": [edit]}])).status_code == 200

    async with db() as s:
        q = select(func.count()).where(m.DocumentEdit.document_id == uuid.UUID(it["id"]))
        assert await s.scalar(q) == 1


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


async def test_a_document_deleted_on_the_tablet_does_not_come_back_with_the_next_pull(
    db: Sessions, http: httpx.AsyncClient
) -> None:
    it = item(await company_id(db))
    await kirim(http, [it])
    async with db() as s, s.begin():
        doc = await s.get(m.Document, uuid.UUID(it["id"]))
        assert doc
        doc.deleted_at = func.now()

    await kirim(http, [it])  # the cloud's page, taken again before it heard of the delete
    await kirim(http, [it | {"status": "CONSUMED"}])  # an older item may still raise the status
    assert (await row(db, it["id"])).deleted_at is not None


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
        "number": "SPA-OTHER",
        "deleted_at": (T0 + timedelta(days=9)).isoformat(),
        "riwayat": [hist()],
        "updated_at": (T0 + timedelta(days=9)).isoformat(),
    }
    assert (await kirim(http, [later])).status_code == 200

    d2 = await row(db, it["id"])  # every field stays; only the history follows
    kept_row = (d2.status, float(d2.qty), d2.number, d2.deleted_at)
    assert kept_row == (kept, 15000, "SPA-CLOUD-1", None)
    async with db() as s:
        assert await s.scalar(select(func.count()).select_from(m.DocumentEdit)) == 1


async def test_cancelled_is_never_reopened_by_a_newer_open(
    db: Sessions, http: httpx.AsyncClient
) -> None:
    """Status rank OPEN < CANCELLED < IN_USE < CONSUMED (cloud contract 4.8): never lowered."""
    it = item(await company_id(db), status="CANCELLED")
    await kirim(http, [it])

    later = (T0 + timedelta(hours=1)).isoformat()
    reopen = it | {"status": "OPEN", "qty": "20000", "updated_at": later}
    assert (await kirim(http, [reopen])).status_code == 200

    d = await row(db, it["id"])  # other fields still follow the newer item
    assert (d.status, float(d.qty)) == ("CANCELLED", 20000)


async def test_a_higher_status_wins_even_when_older(db: Sessions, http: httpx.AsyncClient) -> None:
    it = item(await company_id(db), updated_at=(T0 + timedelta(hours=2)).isoformat())
    await kirim(http, [it])

    cancel = it | {"status": "CANCELLED", "qty": "1", "updated_at": T0.isoformat()}
    before = await outbox_count(db)
    assert (await kirim(http, [cancel])).status_code == 200

    d = await row(db, it["id"])  # only the status moves, and nothing is queued back to the cloud
    assert (d.status, float(d.qty)) == ("CANCELLED", 15000)
    assert await outbox_count(db) == before


async def test_locked_row_follows_only_the_conflict_flag(
    db: Sessions, http: httpx.AsyncClient
) -> None:
    it = item(await company_id(db))
    await kirim(http, [it])
    async with db() as s, s.begin():
        d = await s.get(m.Document, uuid.UUID(it["id"]))
        assert d
        d.status = "IN_USE"

    later = datetime.now(UTC) + timedelta(days=1)  # newer than the row's own stamp just now
    flagged = it | {"conflict": True, "updated_at": later.isoformat()}
    await kirim(http, [flagged])

    assert (await row(db, it["id"])).conflict is True


async def test_update_into_a_clash_with_a_gate_row(db: Sessions, http: httpx.AsyncClient) -> None:
    async with db() as s:
        local = await s.scalar(select(m.Document).where(m.Document.number == "SPA-2026-000123"))
    assert local
    it = item(local.company_id)
    await kirim(http, [it])

    moved = it | {"number": "SPA-2026-000123", "updated_at": (T0 + timedelta(hours=1)).isoformat()}
    assert (await kirim(http, [moved])).status_code == 200

    assert (await row(db, str(local.id))).conflict is True
    assert (await row(db, it["id"])).conflict is False


async def test_update_out_of_a_clash(db: Sessions, http: httpx.AsyncClient) -> None:
    cid = await company_id(db)
    first, second = item(cid), item(cid)
    await kirim(http, [first, second])
    assert (await row(db, second["id"])).conflict is True

    fixed = second | {
        "number": "SPA-CLOUD-2",
        "conflict": False,
        "updated_at": (T0 + timedelta(hours=1)).isoformat(),
    }
    await kirim(http, [fixed])

    assert (await row(db, second["id"])).conflict is False


async def test_two_items_of_one_page_clash(db: Sessions, http: httpx.AsyncClient) -> None:
    cid = await company_id(db)
    a, b = item(cid), item(cid, number="spa-cloud-1")

    assert (await kirim(http, [a, b])).json() == {"diterima": 2}

    assert [(await row(db, x["id"])).conflict for x in (a, b)] == [False, True]


async def test_queued_flag_is_the_gate_rows_documents_event(
    db: Sessions, http: httpx.AsyncClient
) -> None:
    async with db() as s:
        local = await s.scalar(select(m.Document).where(m.Document.number == "SPA-2026-000123"))
        mark = await s.scalar(select(func.coalesce(func.max(m.Outbox.seq), 0)))
    assert local
    await kirim(http, [item(local.company_id, number="SPA-2026-000123")])

    async with db() as s:
        rows = list(await s.scalars(select(m.Outbox).where(m.Outbox.seq > mark)))
    assert [(r.kind, r.payload["id"]) for r in rows] == [("documents", str(local.id))]


async def test_pulled_delete_does_not_hide_an_in_use_row(
    db: Sessions, http: httpx.AsyncClient
) -> None:
    it = item(await company_id(db))
    await kirim(http, [it])
    async with db() as s, s.begin():
        d = await s.get(m.Document, uuid.UUID(it["id"]))
        assert d
        d.status = "IN_USE"

    gone = it | {"deleted_at": T0.isoformat(), "updated_at": (T0 + timedelta(days=9)).isoformat()}
    await kirim(http, [gone])

    assert (await row(db, it["id"])).deleted_at is None


async def test_db_error_mid_page_is_503_and_rolls_back(
    db: Sessions, http: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    from sqlalchemy.exc import IntegrityError

    from spbe_edge.sync import inbox_dokumen as mod

    real = mod._apply
    calls = 0

    async def boom(s: AsyncSession, it: mod.Item, site_id: uuid.UUID) -> None:
        nonlocal calls
        calls += 1
        if calls == 2:
            raise IntegrityError("x", {}, Exception("race on uq_documents_number_key"))
        await real(s, it, site_id)

    monkeypatch.setattr(mod, "_apply", boom)
    cid = await company_id(db)
    a, b = item(cid), item(cid, number="SPA-B")

    r = await kirim(http, [a, b])

    assert r.status_code == 503 and r.json()["detail"] == {"reason": "INBOX_RETRY"}
    async with db() as s:
        assert await s.get(m.Document, uuid.UUID(a["id"])) is None


async def test_stub_company_has_the_sentinel_clock_and_is_never_resent(
    db: Sessions, http: httpx.AsyncClient
) -> None:
    cid = uuid.uuid4()
    await kirim(http, [item(cid, company_code="NEW-2", company_name="PT Baru 2")])
    async with db() as s:
        c = await s.get(m.Company, cid)
        assert c and c.updated_at == datetime(2000, 1, 1, tzinfo=UTC)
        mark = await s.scalar(select(func.coalesce(func.max(m.Outbox.seq), 0)))
    r = await http.post("/v1/outbox/resends", headers=AUTH)
    assert r.status_code == 201

    async with db() as s:
        ids = {
            r.payload["id"]
            for r in await s.scalars(
                select(m.Outbox).where(m.Outbox.seq > mark, m.Outbox.kind == "companies")
            )
        }
    assert str(cid) not in ids and ids  # the real companies still go


@pytest.mark.parametrize(
    "bad",
    [
        {"qty": "-1"},
        {"qty": "1e30"},
        {"qty": "100000000000"},  # one digit past numeric(14, 3)
        {"qty": "1.0005"},
        {"valid_to": "9999-12-31T23:59:59-05:00"},
        {"created_at": "0001-01-01T00:00:00+05:00"},
        {"number": "x" * 51},
        {"reason": "x" * 501},
        {"valid_to": (T0 - timedelta(days=1)).isoformat()},
    ],
)
async def test_bad_item_is_skipped_not_blocking(
    db: Sessions,
    http: httpx.AsyncClient,
    bad: dict[str, Any],
    caplog: pytest.LogCaptureFixture,
) -> None:
    good = item(await company_id(db))
    broken = item(await company_id(db), **({"number": "SECRET-NUMBER"} | bad))

    with caplog.at_level("WARNING"):
        r = await kirim(http, [good, broken])

    assert (r.status_code, r.json()) == (200, {"diterima": 2})
    async with db() as s:
        assert await s.get(m.Document, uuid.UUID(good["id"])) is not None
        assert await s.get(m.Document, uuid.UUID(broken["id"])) is None
    assert broken["id"] in caplog.text and "SECRET-NUMBER" not in caplog.text


@pytest.mark.parametrize(
    "bad",
    [
        {"id": "bukan-uuid"},
        {"source": "GATE", "reason": " p "},  # under 2 characters once trimmed
        {"number": "SPA\x00X"},
        {"created_by_name": "a\x00b"},
        {
            "riwayat": [
                {
                    "id": str(uuid.uuid4()),
                    "at": T0.isoformat(),
                    "by_name": "x\x00",
                    "origin": "CLOUD",
                    "reason": "r",
                }
            ]
        },
    ],
)
async def test_other_bad_items_are_skipped_too(
    db: Sessions, http: httpx.AsyncClient, bad: dict[str, Any]
) -> None:
    good = item(await company_id(db))

    r = await kirim(http, [item(await company_id(db), **bad), 5, good])

    assert (r.status_code, r.json()) == (200, {"diterima": 3})
    async with db() as s:
        assert await s.scalar(select(func.count()).where(m.Document.number == good["number"])) == 1


async def test_too_many_items_is_400(http: httpx.AsyncClient) -> None:
    r = await kirim(http, [{}] * 501)
    assert r.status_code == 400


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
        {"dokumen": [], "waktu_server": "nanti"},
        {"dokumen": []},
    ],
)
async def test_bad_envelope_is_400(http: httpx.AsyncClient, bad: dict[str, Any]) -> None:
    r = await http.post("/v1/inbox/documents", json=bad, headers=AUTH)
    assert r.status_code == 400


async def test_body_that_is_not_an_object_is_400(http: httpx.AsyncClient) -> None:
    r = await http.post("/v1/inbox/documents", json=[1], headers=AUTH)
    assert r.status_code == 400


async def test_oversized_body_is_413(http: httpx.AsyncClient) -> None:
    r = await http.post("/v1/inbox/documents", content=b"x" * (2 * 1024 * 1024 + 1), headers=AUTH)
    assert r.status_code == 413

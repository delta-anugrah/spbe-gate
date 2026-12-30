"""The gate events in the loopback outbox (serah.py): agen-lokasi lists the unsent ones, acks each
with its revision and the cloud's answer, then fetches and acks their photos."""

import hashlib
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx
import pytest
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from test_serah import AUTH, client, token_file
from test_serah_foto import WEBP, ada, simpan

from spbe_edge.db import models as m

Sessions = async_sessionmaker[AsyncSession]
T0 = datetime(2026, 12, 29, 2, 0, tzinfo=UTC)


@pytest.fixture
async def http(db: Sessions, tmp_path: Path) -> AsyncIterator[httpx.AsyncClient]:
    async with client(db, token_file(tmp_path)) as c:
        yield c


async def event(db: Sessions, at: datetime = T0, **kw: Any) -> m.SiteEvent:
    fields: dict[str, Any] = {"code": "HOLD", "data": {"hold": "FACE_MISMATCH"}} | kw
    row = m.SiteEvent(id=uuid.uuid4(), at=at, source_id=str(uuid.uuid4()), **fields)
    async with db() as s, s.begin():
        s.add(row)
    return row


async def photo(db: Sessions, tmp_path: Path, row: m.SiteEvent, kind: str = "cctv") -> m.EventPhoto:
    photo_id = uuid.uuid4()
    path = tmp_path / f"{photo_id}.webp"
    path.write_bytes(WEBP)
    foto = m.EventPhoto(
        photo_id=photo_id,
        event_id=row.id,
        kind=kind,
        sha256=hashlib.sha256(WEBP).hexdigest(),
        path=str(path),
        size=len(WEBP),
    )
    async with db() as s, s.begin():
        s.add(foto)
    return foto


def no_file(path: str) -> None:
    """A folder in its place: unlink raises."""
    Path(path).unlink()
    Path(path).mkdir()


async def stored(db: Sessions, row: m.SiteEvent) -> m.SiteEvent:
    async with db() as s:
        found = await s.get(m.SiteEvent, row.id)
    assert found is not None
    return found


async def listed(http: httpx.AsyncClient, limit: int | None = None) -> list[str]:
    params = {"limit": limit} if limit else {}
    r = await http.get("/v1/outbox/site-events", params=params, headers=AUTH)
    assert r.status_code == 200, r.text
    return [e["id"] for e in r.json()["events"]]


async def ack(http: httpx.AsyncClient, row: m.SiteEvent, result: str, revision: int = 1) -> int:
    body = {"acks": [{"id": str(row.id), "revision": revision, "result": result}]}
    r = await http.post("/v1/outbox/site-event-acks", json=body, headers=AUTH)
    assert r.status_code == 200, r.text
    n: int = r.json()["acked"]
    return n


async def photo_ids(http: httpx.AsyncClient) -> list[str]:
    r = await http.get("/v1/outbox/event-photos", headers=AUTH)
    assert r.status_code == 200, r.text
    return [p["photo_id"] for p in r.json()["photos"]]


async def test_lists_the_unsent_events_as_the_contract_items(
    db: Sessions, http: httpx.AsyncClient
) -> None:
    visit = uuid.uuid4()
    later = await event(
        db,
        T0 + timedelta(seconds=5),
        until=T0 + timedelta(seconds=9),
        lane="IN-1",
        visit_id=visit,
        attempt_id=uuid.uuid4(),
        revision=2,
    )
    first = await event(db)
    await event(db, sent_at=T0, result="baru")

    r = await http.get("/v1/outbox/site-events", headers=AUTH)

    assert r.status_code == 200, r.text
    one, two = r.json()["events"]
    assert set(one) == {"id", "revision", "code", "at", "until", "lane", "visit_id", "data"}
    assert (one["id"], one["until"], one["lane"], one["visit_id"]) == (
        str(first.id),
        None,
        None,
        None,
    )
    assert datetime.fromisoformat(one["at"]) == T0
    assert (two["id"], two["revision"], two["code"]) == (str(later.id), 2, "HOLD")
    assert (two["lane"], two["visit_id"]) == ("IN-1", str(visit))
    assert datetime.fromisoformat(two["until"]) == T0 + timedelta(seconds=9)
    assert two["data"] == {"hold": "FACE_MISMATCH"}


async def test_events_limit(db: Sessions, http: httpx.AsyncClient) -> None:
    rows = [await event(db, T0 + timedelta(seconds=i)) for i in (2, 0, 1)]

    assert await listed(http, 2) == [str(rows[1].id), str(rows[2].id)]
    assert len(await listed(http, 500)) == 3
    for bad in (0, 501):
        r = await http.get("/v1/outbox/site-events", params={"limit": bad}, headers=AUTH)
        assert r.status_code == 422


async def test_ack_marks_sent_with_the_answer(db: Sessions, http: httpx.AsyncClient) -> None:
    row = await event(db)

    assert await ack(http, row, "baru") == 1
    assert await ack(http, row, "sudah") == 0
    assert await listed(http) == []
    found = await stored(db, row)
    assert found.sent_at is not None and found.result == "baru"


async def test_ack_of_an_older_revision_leaves_the_row_listed(
    db: Sessions, http: httpx.AsyncClient
) -> None:
    row = await event(db)
    async with db() as s, s.begin():
        await s.execute(update(m.SiteEvent).where(m.SiteEvent.id == row.id).values(revision=2))

    assert await ack(http, row, "baru", revision=1) == 0
    assert await listed(http) == [str(row.id)]
    assert (await stored(db, row)).result is None
    assert await ack(http, row, "diperbarui", revision=2) == 1


async def test_a_refused_event_keeps_its_reason_and_is_not_listed_again(
    db: Sessions, http: httpx.AsyncClient
) -> None:
    row = await event(db)
    behind = await event(db, T0 + timedelta(seconds=1))

    assert await ack(http, row, "tolak:data-tipe") == 1
    assert await listed(http) == [str(behind.id)]
    assert (await stored(db, row)).result == "tolak:data-tipe"


async def test_ack_body_is_validated(db: Sessions, http: httpx.AsyncClient) -> None:
    row = await event(db)
    good = {"id": str(row.id), "revision": 1, "result": "baru"}
    bad: list[dict[str, Any]] = [
        {"id": "nope"},
        {"revision": 0},
        {"revision": 2**31},
        {"result": ""},
        {"result": "x" * 101},
        {"result": "tolak:\x00"},
    ]
    bodies: list[dict[str, Any]] = [{}, {"acks": []}, {"acks": [good] * 501}]
    for body in bodies + [{"acks": [good | change]} for change in bad]:
        r = await http.post("/v1/outbox/site-event-acks", json=body, headers=AUTH)
        assert r.status_code == 422, body
    assert await listed(http) == [str(row.id)]


async def test_a_photo_is_listed_once_its_event_was_sent(
    db: Sessions, http: httpx.AsyncClient, tmp_path: Path
) -> None:
    row = await event(db)
    foto = await photo(db, tmp_path, row, "plate")

    assert await photo_ids(http) == []
    await ack(http, row, "baru")
    r = await http.get("/v1/outbox/event-photos", headers=AUTH)
    got = await http.get(f"/v1/outbox/event-photos/{foto.photo_id}", headers=AUTH)

    assert r.json() == {
        "photos": [
            {
                "photo_id": str(foto.photo_id),
                "event_id": str(row.id),
                "kind": "plate",
                "sha256": foto.sha256,
                "size": len(WEBP),
            }
        ]
    }
    assert (got.status_code, got.headers["content-type"], got.content) == (200, "image/webp", WEBP)


async def test_event_photos_limit_and_unknown(
    db: Sessions, http: httpx.AsyncClient, tmp_path: Path
) -> None:
    row = await event(db, sent_at=T0, result="baru")
    for _ in range(3):
        await photo(db, tmp_path, row)

    r = await http.get("/v1/outbox/event-photos", params={"limit": 2}, headers=AUTH)
    bad = await http.get("/v1/outbox/event-photos", params={"limit": 0}, headers=AUTH)
    unknown = await http.get(f"/v1/outbox/event-photos/{uuid.uuid4()}", headers=AUTH)

    assert len(r.json()["photos"]) == 2
    assert bad.status_code == 422
    assert (unknown.status_code, unknown.json()["detail"]) == (404, {"reason": "PHOTO_NOT_FOUND"})


async def test_acked_photos_lose_their_file(
    db: Sessions, http: httpx.AsyncClient, tmp_path: Path
) -> None:
    row = await event(db, sent_at=T0, result="baru")
    done = await photo(db, tmp_path, row)
    other = await photo(db, tmp_path, row, "plate")
    body = {"photo_ids": [str(done.photo_id)]}

    r = await http.post("/v1/outbox/event-photo-acks", json=body, headers=AUTH)
    again = await http.post("/v1/outbox/event-photo-acks", json=body, headers=AUTH)
    fetched = await http.get(f"/v1/outbox/event-photos/{done.photo_id}", headers=AUTH)

    assert (r.status_code, r.json()) == (200, {"acknowledged": 1})
    assert again.json() == {"acknowledged": 0}
    assert fetched.status_code == 404
    assert not ada(done.path) and ada(other.path)
    assert await photo_ids(http) == [str(other.photo_id)]


async def test_a_refused_events_photo_is_given_up(
    db: Sessions, http: httpx.AsyncClient, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    row = await event(db)
    foto = await photo(db, tmp_path, row)
    await ack(http, row, "tolak:field-asing")

    assert await photo_ids(http) == []
    assert not ada(foto.path)
    assert caplog.text.count(str(foto.photo_id)) == 1
    async with db() as s:
        sent = await s.scalar(
            select(m.EventPhoto.sent_at).where(m.EventPhoto.photo_id == foto.photo_id)
        )
    assert sent is not None


async def test_a_week_old_event_photo_is_given_up(
    db: Sessions, http: httpx.AsyncClient, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    row = await event(db)  # never sent: the photo still must not wait for ever
    foto = await photo(db, tmp_path, row)
    async with db() as s, s.begin():
        await s.execute(
            update(m.EventPhoto)
            .where(m.EventPhoto.photo_id == foto.photo_id)
            .values(created_at=func.now() - timedelta(days=7, minutes=1))
        )

    assert await photo_ids(http) == []
    assert not ada(foto.path)
    assert str(foto.photo_id) in caplog.text and str(row.id) in caplog.text


async def test_a_tunda_is_no_answer_the_event_stays_listed(
    db: Sessions, http: httpx.AsyncClient
) -> None:
    row = await event(db)

    assert await ack(http, row, "tunda:batas-harian") == 0
    assert await listed(http) == [str(row.id)]
    assert (await stored(db, row)).result is None


async def test_a_rewritten_events_photo_waits_for_the_new_revision(
    db: Sessions, http: httpx.AsyncClient, tmp_path: Path
) -> None:
    row = await event(db, sent_at=T0, result="baru")
    foto = await photo(db, tmp_path, row)
    assert await photo_ids(http) == [str(foto.photo_id)]
    again = {"revision": 2, "sent_at": None, "result": None}
    async with db() as s, s.begin():
        await s.execute(update(m.SiteEvent).where(m.SiteEvent.id == row.id).values(**again))

    assert await photo_ids(http) == []
    await ack(http, row, "diperbarui", revision=2)
    assert await photo_ids(http) == [str(foto.photo_id)] and ada(foto.path)


async def test_one_file_that_will_not_go_leaves_none_of_the_others(
    db: Sessions, http: httpx.AsyncClient, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    row = await event(db)
    first, second, third = [await photo(db, tmp_path, row) for _ in range(3)]
    no_file(first.path)
    await ack(http, row, "tolak:field-asing")

    assert await photo_ids(http) == []
    assert not ada(second.path) and not ada(third.path)
    said = [r.getMessage() for r in caplog.records if r.name == "spbe_edge.serah"]
    assert all("given up" in m for m in said[:3]) and len(said) == 4  # told before any file goes
    assert "Error" in said[3] and first.path not in caplog.text


async def test_every_event_route_needs_the_token(
    db: Sessions, http: httpx.AsyncClient, tmp_path: Path
) -> None:
    row = await event(db, sent_at=T0, result="baru")
    foto = await photo(db, tmp_path, row)
    acks = {"acks": [{"id": str(row.id), "revision": 1, "result": "baru"}]}
    for headers in ({}, {"Authorization": "Bearer " + "0" * 64}):
        replies = [
            await http.get("/v1/outbox/site-events", headers=headers),
            await http.post("/v1/outbox/site-event-acks", json=acks, headers=headers),
            await http.get("/v1/outbox/event-photos", headers=headers),
            await http.get(f"/v1/outbox/event-photos/{foto.photo_id}", headers=headers),
            await http.post(
                "/v1/outbox/event-photo-acks",
                json={"photo_ids": [str(foto.photo_id)]},
                headers=headers,
            ),
        ]
        assert [r.status_code for r in replies] == [401] * 5
    assert ada(foto.path)


async def test_the_visit_outbox_answers_the_same_beside_a_backlog(
    db: Sessions, http: httpx.AsyncClient, tmp_path: Path
) -> None:
    await simpan(db, tmp_path)
    paths = ("/v1/outbox/events", "/v1/outbox/photos")
    before = [(await http.get(p, headers=AUTH)).content for p in paths]
    async with db() as s, s.begin():
        s.add_all(
            m.SiteEvent(code="HOLD", at=T0, source_id=f"backlog:{i}", data={}) for i in range(1000)
        )

    assert [(await http.get(p, headers=AUTH)).content for p in paths] == before
    assert len(await listed(http)) == 200

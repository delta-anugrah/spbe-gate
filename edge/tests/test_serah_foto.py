"""The gate photos in the loopback outbox (serah.py): agen-lokasi lists the unsent ones, fetches
each one's bytes and acks it, which deletes the file. Same bearer as the events."""

import hashlib
import uuid
from collections.abc import AsyncIterator
from datetime import timedelta
from pathlib import Path
from typing import Any

import httpx
import pytest
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from test_serah import AUTH, client, token_file

from spbe_edge.db import models as m

Sessions = async_sessionmaker[AsyncSession]
WEBP = b"RIFF\x00\x00\x00\x00WEBPVP8L fake"


def ada(path: str) -> bool:
    return Path(path).exists()


def hapus(path: str) -> None:
    Path(path).unlink()


@pytest.fixture
async def http(db: Sessions, tmp_path: Path) -> AsyncIterator[httpx.AsyncClient]:
    async with client(db, token_file(tmp_path)) as c:
        yield c


async def simpan(db: Sessions, tmp_path: Path, jenis: str = "masuk") -> m.GatePhoto:
    photo_id = uuid.uuid4()
    path = tmp_path / f"{photo_id}.webp"
    path.write_bytes(WEBP)
    row = m.GatePhoto(
        photo_id=photo_id,
        visit_id=uuid.uuid4(),
        jenis=jenis,
        sha256=hashlib.sha256(WEBP).hexdigest(),
        path=str(path),
        size=len(WEBP),
    )
    async with db() as s, s.begin():
        s.add(row)
    return row


async def test_lists_the_unsent_photos(
    db: Sessions, http: httpx.AsyncClient, tmp_path: Path
) -> None:
    first = await simpan(db, tmp_path)
    second = await simpan(db, tmp_path, "keluar")
    async with db() as s, s.begin():
        await s.execute(
            update(m.GatePhoto)
            .where(m.GatePhoto.photo_id == second.photo_id)
            .values(sent_at=func.now())
        )

    r = await http.get("/v1/outbox/photos", params={"limit": 50}, headers=AUTH)

    assert r.status_code == 200, r.text
    assert r.json() == {
        "photos": [
            {
                "photo_id": str(first.photo_id),
                "visit_id": str(first.visit_id),
                "jenis": "masuk",
                "sha256": first.sha256,
                "size": len(WEBP),
            }
        ]
    }


async def test_a_week_old_unsent_photo_is_given_up(
    db: Sessions, http: httpx.AsyncClient, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    stale = await simpan(db, tmp_path)
    fresh = await simpan(db, tmp_path)
    async with db() as s, s.begin():
        await s.execute(
            update(m.GatePhoto)
            .where(m.GatePhoto.photo_id == stale.photo_id)
            .values(created_at=func.now() - timedelta(days=7, minutes=1))
        )

    r = await http.get("/v1/outbox/photos", headers=AUTH)

    assert [p["photo_id"] for p in r.json()["photos"]] == [str(fresh.photo_id)]
    assert not ada(stale.path) and ada(fresh.path)
    assert str(stale.photo_id) in caplog.text and str(stale.visit_id) in caplog.text
    async with db() as s:
        sent = await s.scalar(
            select(m.GatePhoto.sent_at).where(m.GatePhoto.photo_id == stale.photo_id)
        )
    assert sent is not None


async def test_limit(db: Sessions, http: httpx.AsyncClient, tmp_path: Path) -> None:
    for _ in range(3):
        await simpan(db, tmp_path)

    r = await http.get("/v1/outbox/photos", params={"limit": 2}, headers=AUTH)
    bad = await http.get("/v1/outbox/photos", params={"limit": 0}, headers=AUTH)

    assert len(r.json()["photos"]) == 2
    assert bad.status_code == 422


async def test_get_gives_the_webp(db: Sessions, http: httpx.AsyncClient, tmp_path: Path) -> None:
    row = await simpan(db, tmp_path)

    r = await http.get(f"/v1/outbox/photos/{row.photo_id}", headers=AUTH)

    assert (r.status_code, r.headers["content-type"], r.content) == (200, "image/webp", WEBP)


async def test_unknown_or_missing_photo_is_404(
    db: Sessions, http: httpx.AsyncClient, tmp_path: Path
) -> None:
    row = await simpan(db, tmp_path)
    hapus(row.path)

    gone = await http.get(f"/v1/outbox/photos/{row.photo_id}", headers=AUTH)
    unknown = await http.get(f"/v1/outbox/photos/{uuid.uuid4()}", headers=AUTH)

    assert (gone.status_code, unknown.status_code) == (404, 404)
    assert unknown.json()["detail"] == {"reason": "PHOTO_NOT_FOUND"}


async def test_ack_marks_sent_and_deletes_the_file(
    db: Sessions, http: httpx.AsyncClient, tmp_path: Path
) -> None:
    row = await simpan(db, tmp_path)
    other = await simpan(db, tmp_path)

    r = await http.post(
        "/v1/outbox/photo-acks", json={"photo_ids": [str(row.photo_id)]}, headers=AUTH
    )
    again = await http.post(
        "/v1/outbox/photo-acks", json={"photo_ids": [str(row.photo_id)]}, headers=AUTH
    )
    listed = await http.get("/v1/outbox/photos", headers=AUTH)
    fetched = await http.get(f"/v1/outbox/photos/{row.photo_id}", headers=AUTH)

    assert (r.status_code, r.json()) == (200, {"acknowledged": 1})
    assert again.json() == {"acknowledged": 0}
    assert not ada(row.path) and ada(other.path)
    assert [p["photo_id"] for p in listed.json()["photos"]] == [str(other.photo_id)]
    assert fetched.status_code == 404
    async with db() as s:
        sent = await s.scalar(
            select(m.GatePhoto.sent_at).where(m.GatePhoto.photo_id == row.photo_id)
        )
    assert sent is not None


async def test_ack_body_is_validated(http: httpx.AsyncClient) -> None:
    bodies: list[dict[str, Any]] = [{"photo_ids": []}, {"photo_ids": ["nope"]}, {}]
    for body in bodies:
        r = await http.post("/v1/outbox/photo-acks", json=body, headers=AUTH)
        assert r.status_code == 422


async def test_every_photo_route_needs_the_token(
    db: Sessions, http: httpx.AsyncClient, tmp_path: Path
) -> None:
    row = await simpan(db, tmp_path)
    wrong = {"Authorization": "Bearer " + "0" * 64}
    for headers in ({}, wrong):
        listed = await http.get("/v1/outbox/photos", headers=headers)
        fetched = await http.get(f"/v1/outbox/photos/{row.photo_id}", headers=headers)
        acked = await http.post(
            "/v1/outbox/photo-acks", json={"photo_ids": [str(row.photo_id)]}, headers=headers
        )
        assert (listed.status_code, fetched.status_code, acked.status_code) == (401, 401, 401)
    assert ada(row.path)

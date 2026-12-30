"""The loopback outbox API for agen-lokasi (/v1/outbox): unsent rows by seq, marked by
event_id, behind a bearer token read from a 0600 file."""

import secrets
import uuid
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import httpx
import pytest
from helpers import JENIS, Scripted, valid
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from spbe_edge.api.app import create_app
from spbe_edge.api.deps import Services
from spbe_edge.config import EvidenceConfig, load_config
from spbe_edge.db import models as m
from spbe_edge.devices.camera import CameraRegistry
from spbe_edge.serah import KINDS, create_serah_app

Sessions = async_sessionmaker[AsyncSession]
TOKEN = secrets.token_hex(32)
AUTH = {"Authorization": f"Bearer {TOKEN}"}


def token_file(tmp_path: Path, content: str = TOKEN, mode: int = 0o600) -> Path:
    path = tmp_path / "serah-token"
    path.write_text(content + "\n")
    path.chmod(mode)
    return path


def client(db: Sessions, path: Path | None) -> httpx.AsyncClient:
    app = create_serah_app(db, str(path) if path else None, EvidenceConfig())
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://serah")


@pytest.fixture
async def http(db: Sessions, tmp_path: Path) -> AsyncIterator[httpx.AsyncClient]:
    async with client(db, token_file(tmp_path)) as c:
        yield c


async def ambil(http: httpx.AsyncClient, batas: int = 500) -> list[dict[str, Any]]:
    r = await http.get("/v1/outbox/events", params={"limit": batas}, headers=AUTH)
    assert r.status_code == 200, r.text
    rows: list[dict[str, Any]] = r.json()["events"]
    return rows


async def tandai(http: httpx.AsyncClient, ids: list[str]) -> int:
    r = await http.post("/v1/outbox/acks", json={"event_ids": ids}, headers=AUTH)
    assert r.status_code == 200, r.text
    n: int = r.json()["acknowledged"]
    return n


def test_kinds_are_the_six_tables() -> None:
    assert KINDS == set(JENIS)
    assert len(KINDS) == 6  # five since 0004, crews again since 0028


async def test_ambil_returns_unsent_rows_by_seq(http: httpx.AsyncClient) -> None:
    rows = await ambil(http)

    assert len(rows) >= 4
    assert [r["seq"] for r in rows] == sorted(r["seq"] for r in rows)
    for r in rows:
        assert r["kind"] in JENIS  # the table name as stored, not the contract jenis
        valid(JENIS[r["kind"]], r["payload"])


async def test_batas(http: httpx.AsyncClient) -> None:
    assert len(await ambil(http, 2)) == 2
    for batas in (0, 501):
        r = await http.get("/v1/outbox/events", params={"limit": batas}, headers=AUTH)
        assert r.status_code == 422


async def test_tandai_is_idempotent(http: httpx.AsyncClient) -> None:
    rows = await ambil(http)
    first_two = [r["event_id"] for r in rows[:2]]

    assert await tandai(http, first_two) == 2
    assert await tandai(http, first_two) == 0
    assert [r["event_id"] for r in await ambil(http)][0] == rows[2]["event_id"]


async def test_tandai_body_is_validated(http: httpx.AsyncClient) -> None:
    bodies: list[dict[str, Any]] = [{"event_ids": []}, {"event_ids": ["nope"]}, {}]
    for body in bodies:
        r = await http.post("/v1/outbox/acks", json=body, headers=AUTH)
        assert r.status_code == 422


async def test_late_commit_is_still_handed_over(db: Sessions, http: httpx.AsyncClient) -> None:
    async with db() as late, late.begin():
        company = m.Company(code="LATE-001", name="PT Telat", kind="AGENT")
        late.add(company)
        await late.flush()  # its seq is taken now, its row stays invisible until the commit
        async with db() as s, s.begin():  # a later write that commits first: a higher seq
            other = await s.scalar(select(m.Company).where(m.Company.code == "TRP-001"))
            assert other is not None
            other.name = "PT Duluan"
        handed = await ambil(http)
        await tandai(http, [r["event_id"] for r in handed])
        assert all(r["payload"]["id"] != str(company.id) for r in handed)

    rows = await ambil(http)
    assert [r["payload"]["id"] for r in rows] == [str(company.id)]
    assert rows[0]["seq"] < max(r["seq"] for r in handed)


async def test_sent_rows_are_not_handed_again(db: Sessions, http: httpx.AsyncClient) -> None:
    async with db() as s, s.begin():
        await s.execute(update(m.Outbox).values(sent_at=func.now()))

    assert await ambil(http) == []


async def test_ulang_enqueues_every_row_again(db: Sessions, http: httpx.AsyncClient) -> None:
    first = await ambil(http)
    await tandai(http, [r["event_id"] for r in first])
    assert await ambil(http) == []

    r = await http.post("/v1/outbox/resends", headers=AUTH)
    assert r.status_code == 201, r.text
    again = await ambil(http)
    async with db() as s:
        live = sum(
            [
                await s.scalar(select(func.count()).select_from(t)) or 0
                for t in (m.Company, m.Vehicle, m.Crew, m.Document, m.Visit, m.Override)
            ]
        )
    assert r.json() == {"queued": live} and len(again) == min(live, 500)
    assert {x["event_id"] for x in again}.isdisjoint(x["event_id"] for x in first)
    kinds = [x["kind"] for x in again]
    assert kinds.index("companies") < kinds.index("vehicles")  # parents first


@pytest.mark.parametrize(
    ("headers", "status"),
    [
        ({}, 401),
        ({"Authorization": "Bearer " + "0" * 64}, 401),
        ({"Authorization": "Bearer " + TOKEN.upper()}, 401),
        ({"Authorization": "Basic " + TOKEN}, 401),
        ({"Authorization": TOKEN}, 401),
    ],
)
async def test_token_refusals(
    http: httpx.AsyncClient, headers: dict[str, str], status: int
) -> None:
    body = {"event_ids": [str(uuid.uuid4())]}
    for r in (
        await http.get("/v1/outbox/events", headers=headers),
        await http.post("/v1/outbox/acks", json=body, headers=headers),
        await http.post("/v1/outbox/resends", headers=headers),
    ):
        assert r.status_code == status
        assert r.json() == {"detail": {"reason": "OUTBOX_TOKEN"}}


@pytest.mark.parametrize("broken", ["mode", "none", "short", "missing", "upper"])
async def test_token_file_problems(db: Sessions, tmp_path: Path, broken: str) -> None:
    path: Path | None = tmp_path / "absent"
    if broken == "mode":
        path = token_file(tmp_path, mode=0o640)
    elif broken == "none":
        path = None
    elif broken == "short":
        path = token_file(tmp_path, content=TOKEN[:63])
    elif broken == "upper":
        path = token_file(tmp_path, content=TOKEN.upper())
    async with client(db, path) as c:
        r = await c.get("/v1/outbox/events", headers=AUTH)
    assert r.status_code == 503
    assert r.json() == {"detail": {"reason": "OUTBOX_TOKEN_FILE"}}


async def test_edge_app_has_no_serah(db: Sessions, face_key: bytes) -> None:
    svc = Services(
        cfg=load_config(Path(__file__).parents[1] / "config.example.yaml"),
        sessions=db,
        face=Scripted({}).engine(),
        cameras=CameraRegistry(),
        face_key=face_key,
    )
    transport = httpx.ASGITransport(app=create_app(svc))
    async with httpx.AsyncClient(transport=transport, base_url="http://edge") as c:
        for path in ("/v1/outbox/events", "/api/v1/outbox/events"):
            assert (await c.get(path, headers=AUTH)).status_code == 404

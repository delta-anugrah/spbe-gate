"""GET /rfid/readers and POST /rfid/readers/{code}/sim (SPEC-EDGE §3.3): what the readers set on the
Reader RFID page read lately, for that page and the Tag RFID page; a sim reader takes a tag."""

import asyncio
from collections.abc import AsyncIterator
from pathlib import Path

import httpx
import pytest
from helpers import ListSource, Scripted
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from test_rfid_readers import DESK_EPC, _reader

from spbe_edge.api.app import create_app
from spbe_edge.api.deps import Services
from spbe_edge.config import load_config
from spbe_edge.db import models as m
from spbe_edge.devices.camera import CameraRegistry

CFG = load_config(Path(__file__).parents[1] / "config.example.yaml")
Sessions = async_sessionmaker[AsyncSession]


@pytest.fixture
async def edge(db: Sessions, face_key: bytes) -> AsyncIterator[tuple[httpx.AsyncClient, Services]]:
    camera = ListSource([])
    svc = Services(
        cfg=CFG,
        sessions=db,
        face=Scripted({}).engine(),
        cameras=CameraRegistry(lambda _cfg: camera),
        face_key=face_key,
    )
    transport = httpx.ASGITransport(app=create_app(svc))
    async with httpx.AsyncClient(transport=transport, base_url="http://edge") as http:
        yield http, svc
    await svc.rfid.stop()


async def test_a_tag_put_on_a_sim_reader_shows_in_its_reads(
    edge: tuple[httpx.AsyncClient, Services], db: Sessions
) -> None:
    http, svc = edge
    await _reader(db)
    await svc.rfid.reload()

    put = await http.post(
        "/api/rfid/readers/RFID-001/sim", json={"epc": DESK_EPC, "antenna": 4, "rssi": -50}
    )
    await asyncio.sleep(0.05)  # the reader's task takes the read
    readers = (await http.get("/api/rfid/readers")).json()

    assert put.status_code == 204
    [reader] = readers
    assert (reader["code"], reader["connected"], reader["error"]) == ("RFID-001", True, None)
    assert [(r["epc"], r["antenna"], r["count"]) for r in reader["reads"]] == [(DESK_EPC, 4, 1)]


async def test_health_lists_each_real_reader_and_one_not_connected_degrades_it(
    edge: tuple[httpx.AsyncClient, Services], db: Sessions
) -> None:
    http, svc = edge
    await _reader(db)  # sim: left out, so the web shows its light red, "simulasi"
    async with db() as s:  # a UHF reader nobody answers for (port 1 refuses)
        s.add(m.RfidReader(code="RFID-002", name="Off", driver="uhf_tcp", host="127.0.0.1", port=1))
        await s.commit()
    await svc.rfid.reload()

    health = (await http.get("/api/health")).json()

    assert health["rfid"] == {"RFID-002": False}
    assert health["status"] == "degraded"


async def test_only_a_running_sim_reader_takes_a_tag_and_only_a_tag(
    edge: tuple[httpx.AsyncClient, Services],
) -> None:
    http, _ = edge
    unknown = await http.post("/api/rfid/readers/RFID-009/sim", json={"epc": DESK_EPC})
    bad = await http.post("/api/rfid/readers/RFID-009/sim", json={"epc": "not-hex"})

    assert (unknown.status_code, unknown.json()["detail"]["reason"]) == (404, "NO_SIM_READER")
    assert bad.status_code == 422

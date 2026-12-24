"""GET /rfid/readers and POST /rfid/readers/{code}/sim (SPEC-EDGE §3.3): what the readers set on the
Reader RFID page read lately, for that page and the Tag RFID page; a sim reader takes a tag; an
electron_tcp reader's relays, beep and network (a fake reader, no hardware)."""

import asyncio
from collections.abc import AsyncIterator
from dataclasses import dataclass
from pathlib import Path

import httpx
import pytest
from helpers import ListSource, Scripted
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from test_rfid_readers import DESK_EPC, _reader

from spbe_edge.api import rfid as rfid_api
from spbe_edge.api.app import create_app
from spbe_edge.api.deps import Services
from spbe_edge.clock import Clock
from spbe_edge.config import load_config
from spbe_edge.db import models as m
from spbe_edge.db.repo import ReaderSetup
from spbe_edge.devices.base import RfidReader, TagRead
from spbe_edge.devices.camera import CameraRegistry
from spbe_edge.devices.rfid_readers import open_reader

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
        "/api/v1/rfid/readers/RFID-001/sim", json={"epc": DESK_EPC, "antenna": 4, "rssi": -50}
    )
    await asyncio.sleep(0.05)  # the reader's task takes the read
    readers = (await http.get("/api/v1/rfid/readers")).json()

    assert put.status_code == 204
    [reader] = readers
    assert (reader["code"], reader["connected"], reader["error"]) == ("RFID-001", True, None)
    assert [(r["epc"], r["antenna"], r["count"]) for r in reader["reads"]] == [(DESK_EPC, 4, 1)]
    assert [(r["rssi"], r["strength"]) for r in reader["reads"]] == [(-50, 88)]
    assert (reader["firmware"], reader["power_dbm"]) == (None, None)  # a sim reports neither


async def test_health_lists_each_real_reader_and_one_not_connected_degrades_it(
    edge: tuple[httpx.AsyncClient, Services], db: Sessions
) -> None:
    http, svc = edge
    await _reader(db)  # sim: left out, so the web shows its light red, "simulasi"
    async with db() as s:  # a UHF reader nobody answers for (port 1 refuses)
        s.add(m.RfidReader(code="RFID-002", name="Off", driver="uhf_tcp", host="127.0.0.1", port=1))
        await s.commit()
    await svc.rfid.reload()

    health = (await http.get("/api/v1/health")).json()

    assert health["rfid"] == {"RFID-002": False}
    assert health["status"] == "degraded"


async def test_only_a_running_sim_reader_takes_a_tag_and_only_a_tag(
    edge: tuple[httpx.AsyncClient, Services],
) -> None:
    http, _ = edge
    unknown = await http.post("/api/v1/rfid/readers/RFID-009/sim", json={"epc": DESK_EPC})
    bad = await http.post("/api/v1/rfid/readers/RFID-009/sim", json={"epc": "not-hex"})

    assert (unknown.status_code, unknown.json()["detail"]["reason"]) == (404, "NO_SIM_READER")
    assert bad.status_code == 422


class FakeElectron:
    """An electron_tcp reader as the routes see it: controls that answer, or time out."""

    def __init__(self) -> None:
        self.firmware: str | None = "V2.3"
        self.power_dbm_actual: int | None = 30
        self.connected, self.error = True, None
        self.calls: list[tuple[object, ...]] = []
        self.mute = False
        self._stopped = asyncio.Event()

    async def start(self) -> None:
        """Nothing to connect to."""

    async def stop(self) -> None:
        self._stopped.set()

    async def reads(self) -> AsyncIterator[TagRead]:
        await self._stopped.wait()
        return
        yield

    async def set_relay(self, relay1: bool, relay2: bool) -> None:
        await self._answer("relay", relay1, relay2)

    async def test_beep(self, times: int) -> None:
        await self._answer("beep", times)

    async def _answer(self, *call: object) -> None:
        if self.mute:
            raise TimeoutError("the reader said nothing")
        self.calls.append(call)


@dataclass
class Net:
    ip: str = "10.43.0.50"
    netmask: str = "255.255.255.0"
    gateway: str = "10.43.0.1"
    port: int = 6000
    dhcp: bool = False
    mac: str = "AA:BB:CC:DD:EE:01"


@pytest.fixture
async def electron(
    edge: tuple[httpx.AsyncClient, Services], db: Sessions
) -> tuple[httpx.AsyncClient, FakeElectron]:
    """RFID-002 an electron_tcp reader (a fake), RFID-001 a sim reader."""
    http, svc = edge
    fake = FakeElectron()

    def opener(setup: ReaderSetup, clock: Clock) -> RfidReader:
        return fake if setup.driver == "electron_tcp" else open_reader(setup, clock)

    svc.rfid._open = opener
    await _reader(db)
    async with db() as s:
        s.add(
            m.RfidReader(
                code="RFID-002", name="IN", driver="electron_tcp", host="10.43.0.50", port=6000
            )
        )
        await s.commit()
    await svc.rfid.reload()
    return http, fake


async def test_an_electron_reader_reports_its_firmware_and_power(
    electron: tuple[httpx.AsyncClient, FakeElectron],
) -> None:
    http, _ = electron
    readers = {r["code"]: r for r in (await http.get("/api/v1/rfid/readers")).json()}

    assert (readers["RFID-002"]["firmware"], readers["RFID-002"]["power_dbm"]) == ("V2.3", 30)


async def test_relays_and_beep_reach_an_electron_reader(
    electron: tuple[httpx.AsyncClient, FakeElectron],
) -> None:
    http, fake = electron
    relay = await http.post(
        "/api/v1/rfid/readers/RFID-002/relay", json={"relay1": True, "relay2": False}
    )
    beep = await http.post("/api/v1/rfid/readers/RFID-002/beep", json={"times": 2})
    loud = await http.post("/api/v1/rfid/readers/RFID-002/beep", json={"times": 6})

    assert (relay.status_code, beep.status_code, loud.status_code) == (204, 204, 422)
    assert fake.calls == [("relay", True, False), ("beep", 2)]


async def test_controls_refuse_unknown_other_driver_offline_and_mute_readers(
    electron: tuple[httpx.AsyncClient, FakeElectron],
) -> None:
    http, fake = electron
    beep = {"times": 1}
    unknown = await http.post("/api/v1/rfid/readers/RFID-009/beep", json=beep)
    sim = await http.post("/api/v1/rfid/readers/RFID-001/beep", json=beep)
    fake.connected = False
    offline = await http.post("/api/v1/rfid/readers/RFID-002/beep", json=beep)
    fake.connected, fake.mute = True, True
    mute = await http.post("/api/v1/rfid/readers/RFID-002/beep", json=beep)

    assert (unknown.status_code, unknown.json()["detail"]["reason"]) == (404, "NO_READER")
    assert (sim.status_code, sim.json()["detail"]["reason"]) == (409, "NOT_ELECTRON")
    assert (offline.status_code, offline.json()["detail"]["reason"]) == (503, "READER_OFFLINE")
    assert mute.status_code == 503
    assert mute.json()["detail"] == {"reason": "READER_NO_ANSWER", "fault": "TIMEOUT"}
    assert "said nothing" not in mute.text  # never the exception text


async def test_an_electron_readers_network_is_read_and_set_at_its_host(
    electron: tuple[httpx.AsyncClient, FakeElectron], monkeypatch: pytest.MonkeyPatch
) -> None:
    http, fake = electron
    asked: list[tuple[object, ...]] = []

    async def read_network(host: str) -> Net:
        asked.append(("read", host))
        return Net()

    async def set_network(host: str, ip: str, netmask: str, gateway: str, port: int) -> None:
        asked.append(("set", host, ip, netmask, gateway, port))

    monkeypatch.setattr(rfid_api, "read_network", read_network)
    monkeypatch.setattr(rfid_api, "set_network", set_network)
    fake.connected = False  # a wrong address is when the network page is needed
    got = await http.get("/api/v1/rfid/readers/RFID-002/network")
    new = {"ip": "10.43.0.60", "netmask": "255.255.255.0", "gateway": "10.43.0.1", "port": 6001}
    put = await http.post("/api/v1/rfid/readers/RFID-002/network", json=new)
    bad = await http.post("/api/v1/rfid/readers/RFID-002/network", json={**new, "ip": "10.43.0"})
    sim = await http.get("/api/v1/rfid/readers/RFID-001/network")

    assert got.status_code == 200 and got.json()["mac"] == "AA:BB:CC:DD:EE:01"
    assert (put.status_code, bad.status_code, sim.status_code) == (204, 422, 409)
    assert asked == [
        ("read", "10.43.0.50"),
        ("set", "10.43.0.50", "10.43.0.60", "255.255.255.0", "10.43.0.1", 6001),
    ]

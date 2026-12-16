"""The Perangkat page's tab Palang (api/barrier.py): each lane's relay, and a manual pulse."""

import uuid
from collections.abc import AsyncIterator
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest
from fastapi import FastAPI

from spbe_edge.api import barrier
from spbe_edge.config import load_config
from spbe_edge.devices.io_esp32 import Esp32HttpRelay

CFG = load_config(Path(__file__).parents[1] / "config.example.yaml")


class Relay:
    def __init__(self, fail: bool = False) -> None:
        self.ok, self.fail, self.pulses = True, fail, list[tuple[int, int]]()

    async def pulse(self, coil: int, ms: int) -> None:
        if self.fail:
            self.ok = False
            raise FileNotFoundError("USB relay (16c0:05df) not found: is it plugged in?")
        self.pulses.append((coil, ms))


async def client(io: dict[str, Relay]) -> AsyncIterator[httpx.AsyncClient]:
    app = FastAPI()
    app.state.services = SimpleNamespace(cfg=CFG, io=io)
    app.include_router(barrier.router, prefix="/api")
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://e") as c:
        yield c


@pytest.fixture
async def relay() -> Relay:
    return Relay()


async def test_lists_each_lane_relay_and_pulses_one(relay: Relay) -> None:
    async for http in client({"io-1": relay}):
        rows = (await http.get("/api/io/barriers")).json()
        assert [r["lane"] for r in rows] == [ln.id for ln in CFG.lanes]
        assert rows[0]["driver"] == "modbus_tcp" and rows[0]["ok"] is True

        headers = {"x-staff-id": str(uuid.uuid4())}
        r = await http.post("/api/io/barriers/IN-1/open", headers=headers)
        assert r.status_code == 204
        lane = CFG.lanes[0]
        assert relay.pulses == [(lane.io.barrier_coil, CFG.timeouts.barrier_pulse_ms)]


async def test_refuses_an_unknown_lane_and_a_lane_with_no_relay() -> None:
    async for http in client({}):
        assert (await http.post("/api/io/barriers/NOPE/open")).json()["detail"][
            "reason"
        ] == "NO_LANE"
        r = await http.post("/api/io/barriers/IN-1/open")
        assert r.status_code == 409 and r.json()["detail"]["reason"] == "NO_RELAY"
        assert (await http.get("/api/io/barriers")).json()[0]["ok"] is None


async def test_a_failed_pulse_answers_its_reason() -> None:
    async for http in client({"io-1": Relay(fail=True)}):
        r = await http.post("/api/io/barriers/IN-1/open")
        assert r.status_code == 502
        assert r.json()["detail"]["reason"] == "RELAY_FAILED"
        assert "not found" in r.json()["detail"]["error"]


async def test_an_esp32_row_shows_its_relays(monkeypatch: pytest.MonkeyPatch) -> None:
    relay = Esp32HttpRelay("10.42.0.37", 80)

    async def status() -> str:
        relay.ok = True
        return "0100"

    monkeypatch.setattr(relay, "status", status)
    async for http in client({"io-1": relay}):  # type: ignore[dict-item]
        row = (await http.get("/api/io/barriers")).json()[0]
        assert row["ok"] is True and row["relays"] == "0100"

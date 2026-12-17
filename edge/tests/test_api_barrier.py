"""The Perangkat page's tab Palang (api/barrier.py): each lane's relay, and a manual pulse."""

import uuid
from collections.abc import AsyncIterator
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest
from fastapi import FastAPI

from spbe_edge.api import barrier
from spbe_edge.config import Settings, load_config
from spbe_edge.devices.io_esp32 import Esp32HttpRelay

CFG = load_config(Path(__file__).parents[1] / "config.example.yaml")
STAFF = uuid.uuid4()


class Relay:
    def __init__(self, fail: bool = False) -> None:
        self.ok, self.fail, self.pulses = True, fail, list[tuple[int, int]]()

    async def pulse(self, coil: int, ms: int) -> None:
        if self.fail:
            self.ok = False
            raise FileNotFoundError("USB relay (16c0:05df) not found: is it plugged in?")
        self.pulses.append((coil, ms))


IN = CFG.lanes[0]
TWO = CFG.model_copy(  # IN-1 with a left (0) and a right (2) barrier side by side
    update={
        "lanes": [
            IN.model_copy(update={"io": IN.io.model_copy(update={"barrier_coils": [0, 2]})}),
            *CFG.lanes[1:],
        ]
    }
)


async def client(io: dict[str, Relay], cfg: Settings = CFG) -> AsyncIterator[httpx.AsyncClient]:
    app = FastAPI()
    app.state.services = SimpleNamespace(cfg=cfg, io=io)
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
        assert rows[0]["coils"] == [0]
        assert relay.pulses == [(0, CFG.timeouts.barrier_pulse_ms)]
        relay.pulses.clear()
        assert (await http.post("/api/io/barriers/IN-1/open?which=left")).status_code == 204
        assert relay.pulses == [(0, CFG.timeouts.barrier_pulse_ms)]  # its only barrier
        r = await http.post("/api/io/barriers/IN-1/open?which=right")
        assert r.status_code == 409 and r.json()["detail"]["reason"] == "NO_SUCH_BARRIER"
        assert (await http.post("/api/io/barriers/IN-1/open?which=up")).status_code == 422


@pytest.mark.parametrize(
    ("which", "coils"), [("both", [0, 2]), ("left", [0]), ("right", [2]), (None, [0, 2])]
)
async def test_two_barriers_pulse_the_chosen_ones(
    relay: Relay, which: str | None, coils: list[int]
) -> None:
    async for http in client({"io-1": relay}, TWO):
        assert (await http.get("/api/io/barriers")).json()[0]["coils"] == [0, 2]
        url = "/api/io/barriers/IN-1/open" + (f"?which={which}" if which else "")
        assert (await http.post(url)).status_code == 204
        ms = CFG.timeouts.barrier_pulse_ms
        assert sorted(relay.pulses) == [(c, ms) for c in coils]


async def test_refuses_an_unknown_lane_and_a_lane_with_no_relay() -> None:
    async for http in client({}):
        assert (await http.post("/api/io/barriers/NOPE/open")).json()["detail"][
            "reason"
        ] == "NO_LANE"
        r = await http.post("/api/io/barriers/IN-1/open")
        assert r.status_code == 409 and r.json()["detail"]["reason"] == "NO_RELAY"
        assert (await http.get("/api/io/barriers")).json()[0]["ok"] is None


async def test_a_failed_pulse_answers_a_code_never_the_exception_text() -> None:
    async for http in client({"io-1": Relay(fail=True)}):
        r = await http.post("/api/io/barriers/IN-1/open")
        assert r.status_code == 502
        assert r.json()["detail"] == {"reason": "RELAY_FAILED", "fault": "UNREACHABLE"}
        assert "not found" not in r.text


async def test_an_esp32_row_shows_its_relays(monkeypatch: pytest.MonkeyPatch) -> None:
    relay = Esp32HttpRelay("10.42.0.37", 80)

    async def status() -> str:
        relay.ok = True
        return "0100"

    monkeypatch.setattr(relay, "status", status)
    async for http in client({"io-1": relay}):  # type: ignore[dict-item]
        row = (await http.get("/api/io/barriers")).json()[0]
        assert row["ok"] is True and row["relays"] == "0100"


PORTAL = CFG.model_copy(  # IN-1 raises on 1 and 3, lowers on 2 and 4 (Vicki's ESP32 board)
    update={
        "lanes": [
            IN.model_copy(
                update={
                    "io": IN.io.model_copy(update={"barrier_coils": [1, 3], "close_coils": [2, 4]})
                }
            ),
            *CFG.lanes[1:],
        ]
    }
)


@pytest.mark.parametrize(("which", "coils"), [("both", [2, 4]), ("left", [2]), ("right", [4])])
async def test_close_pulses_the_chosen_lowering_relays(
    relay: Relay, which: str, coils: list[int], caplog: pytest.LogCaptureFixture
) -> None:
    async for http in client({"io-1": relay}, PORTAL):
        assert (await http.get("/api/io/barriers")).json()[0]["close_coils"] == [2, 4]
        headers = {"x-staff-id": str(STAFF)}
        r = await http.post(f"/api/io/barriers/IN-1/close?which={which}", headers=headers)
        assert r.status_code == 204
        ms = CFG.timeouts.barrier_pulse_ms
        assert sorted(relay.pulses) == [(c, ms) for c in coils]
        assert "closed by hand" in caplog.text and str(STAFF) in caplog.text


async def test_close_refusals(relay: Relay) -> None:
    async for http in client({"io-1": relay}):
        assert (await http.post("/api/io/barriers/NOPE/close")).status_code == 404
        r = await http.post("/api/io/barriers/IN-1/close")
        assert r.status_code == 409 and r.json()["detail"]["reason"] == "NO_CLOSE_RELAY"
        r = await http.post("/api/io/barriers/IN-1/close?which=right")
        assert r.status_code == 409 and r.json()["detail"]["reason"] == "NO_SUCH_BARRIER"
    async for http in client({}, PORTAL):
        r = await http.post("/api/io/barriers/IN-1/close")
        assert r.status_code == 409 and r.json()["detail"]["reason"] == "NO_RELAY"
    async for http in client({"io-1": Relay(fail=True)}, PORTAL):
        r = await http.post("/api/io/barriers/IN-1/close")
        assert r.status_code == 502 and r.json()["detail"]["reason"] == "RELAY_FAILED"
    assert relay.pulses == []

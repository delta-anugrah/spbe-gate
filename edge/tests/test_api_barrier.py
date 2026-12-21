"""The Perangkat page's tab Palang (api/barrier.py): each lane's relay, and a manual pulse."""

import uuid
from collections.abc import AsyncIterator
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from spbe_edge.api import barrier
from spbe_edge.config import Settings, load_config
from spbe_edge.db.models import BarrierRelays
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


def _shared() -> Settings:
    """IN-1 and OUT-1 on one portal, 1/3 up and 2/4 down; a deep copy, since a save swaps the
    lanes' io bindings in place."""
    cfg = CFG.model_copy(deep=True)
    for lane in cfg.lanes:
        lane.io = lane.io.model_copy(update={"barrier_coils": [1, 3], "close_coils": [2, 4]})
    return cfg


async def relays_client(
    db: async_sessionmaker[AsyncSession], io: dict[str, Relay], cfg: Settings
) -> AsyncIterator[httpx.AsyncClient]:
    app = FastAPI()
    app.state.services = SimpleNamespace(cfg=cfg, io=io, sessions=db, lane_io={})
    app.include_router(barrier.router, prefix="/api")
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://e") as c:
        yield c


async def test_relays_set_on_the_page_move_the_whole_portal_and_are_kept(
    db: async_sessionmaker[AsyncSession], relay: Relay
) -> None:
    cfg = _shared()
    async for http in relays_client(db, {"io-1": relay}, cfg):
        body = {"coils": [2, 4], "close_coils": [3, 3]}  # Vicki's board 2026-12-18
        r = await http.put(
            "/api/io/barriers/IN-1/relays", json=body, headers={"x-staff-id": str(STAFF)}
        )
        assert r.status_code == 204
        rows = (await http.get("/api/io/barriers")).json()
        assert [(r["coils"], r["close_coils"]) for r in rows] == [([2, 4], [3, 3])] * 2
        assert (await http.post("/api/io/barriers/OUT-1/close?which=left")).status_code == 204
        assert relay.pulses == [(3, CFG.timeouts.barrier_pulse_ms)]  # lowers both, one pulse
    async with db() as s:
        saved = (await s.scalars(select(BarrierRelays).order_by(BarrierRelays.lane_id))).all()
    assert [(r.lane_id, r.barrier_coils, r.close_coils, r.updated_by) for r in saved] == [
        ("IN-1", [2, 4], [3, 3], STAFF),
        ("OUT-1", [2, 4], [3, 3], STAFF),
    ]

    fresh = SimpleNamespace(cfg=_shared(), sessions=db, lane_io={})
    await barrier.apply_saved(fresh)  # type: ignore[arg-type]
    assert fresh.cfg.lanes[1].io.close_coils == [3, 3]


@pytest.mark.parametrize(
    ("lane", "body", "code", "reason"),
    [
        ("NOPE", {"coils": [1]}, 404, "NO_LANE"),
        ("OUT-1", {"coils": [0]}, 409, "RELAYS_CLASH"),  # IN-1's raise relay
        ("OUT-1", {"coils": [5, 6], "close_coils": [7]}, 409, "RELAYS_CLASH"),  # not one to one
        ("OUT-1", {"coils": [5, 6, 7]}, 422, None),
    ],
)
async def test_relays_refused(
    db: async_sessionmaker[AsyncSession],
    lane: str,
    body: dict[str, object],
    code: int,
    reason: str | None,
) -> None:
    cfg = CFG.model_copy(deep=True)
    async for http in relays_client(db, {}, cfg):
        r = await http.put(f"/api/io/barriers/{lane}/relays", json=body)
        assert r.status_code == code
        if reason:
            assert r.json()["detail"]["reason"] == reason
    assert cfg.lanes[1].io.barrier_coils == [1]  # nothing changed
    async with db() as s:
        assert (await s.scalars(select(BarrierRelays))).all() == []


async def test_an_esp32_relay_number_must_be_on_the_board(
    db: async_sessionmaker[AsyncSession],
) -> None:
    cfg = CFG.model_copy(deep=True)
    cfg.devices.io_modules[0] = cfg.devices.io_modules[0].model_copy(
        update={"driver": "esp32_http"}
    )
    async for http in relays_client(db, {}, cfg):
        r = await http.put("/api/io/barriers/OUT-1/relays", json={"coils": [5]})
        assert r.status_code == 422
        assert r.json()["detail"] == {"reason": "RELAY_OUT_OF_RANGE", "min": 1, "max": 4}


async def test_a_saved_row_that_no_longer_fits_is_ignored(
    db: async_sessionmaker[AsyncSession],
) -> None:
    async with db.begin() as s:
        s.add(BarrierRelays(lane_id="OUT-1", barrier_coils=[0], close_coils=[]))  # IN-1's relay
    svc = SimpleNamespace(cfg=CFG.model_copy(deep=True), sessions=db, lane_io={})
    await barrier.apply_saved(svc)  # type: ignore[arg-type]
    assert svc.cfg.lanes[1].io.barrier_coils == [1]


class LoopIo:
    def __init__(self, view: tuple[bool, bool | None, bool, object]) -> None:
        self.view = view

    def loop_view(self) -> tuple[bool, bool | None, bool, object]:
        return self.view


async def test_loops_lists_each_lane_loop_as_the_gate_reads_it() -> None:
    since = "2026-12-21T05:00:00Z"
    app = FastAPI()
    lane_io = {
        "IN-1": LoopIo((True, True, False, since)),
        "OUT-1": LoopIo((False, None, True, None)),  # a relay board: the tablet is its loop
    }
    app.state.services = SimpleNamespace(cfg=CFG, io={}, lane_io=lane_io)
    app.include_router(barrier.router, prefix="/api")
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://e") as c:
        rows = {r["lane"]: r for r in (await c.get("/api/io/loops")).json()}
    assert rows["IN-1"]["state"] == "occupied" and rows["IN-1"]["sensor"] is True
    assert rows["IN-1"]["since"].startswith("2026-12-21T05:00:00")
    assert rows["IN-1"]["loop_input"] == CFG.lanes[0].io.loop_input
    assert (rows["OUT-1"]["sensor"], rows["OUT-1"]["state"], rows["OUT-1"]["unreadable"]) == (
        False,
        None,
        False,
    )

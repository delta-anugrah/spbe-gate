"""The Perangkat page's tab Palang (api/barrier.py): each lane's relay, and a manual pulse."""

import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from spbe_edge.api import barrier
from spbe_edge.bus import Bus
from spbe_edge.clock import FakeClock
from spbe_edge.config import Settings, load_config
from spbe_edge.db.models import BarrierRelays, GateEvent
from spbe_edge.devices.io import LaneIo, link_portals
from spbe_edge.devices.io_esp32 import Esp32HttpRelay

CFG = load_config(Path(__file__).parents[1] / "config.example.yaml")
STAFF = uuid.uuid4()
H = {"x-staff-id": str(STAFF)}  # the web proxy sets it on every Palang Darurat press
T0 = datetime(2026, 12, 22, 3, 0, tzinfo=UTC)


class Relay:
    def __init__(self, fail: bool = False) -> None:
        self.ok, self.fail, self.pulses = True, fail, list[tuple[int, int]]()
        self.inputs: dict[int, bool] = {}  # True: a vehicle on that loop
        self.unreadable = False

    async def pulse(self, coil: int, ms: int) -> None:
        if self.fail:
            self.ok = False
            raise FileNotFoundError("USB relay (16c0:05df) not found: is it plugged in?")
        self.pulses.append((coil, ms))

    async def set_coil(self, coil: int, on: bool) -> None:
        pass

    async def read_input(self, idx: int) -> bool:
        if self.unreadable:
            raise OSError("io module unreachable")
        return self.inputs.get(idx, False)


def services(
    io: dict[str, Relay],
    cfg: Settings = CFG,
    db: async_sessionmaker[AsyncSession] | None = None,
    watch: bool = True,
) -> SimpleNamespace:
    """As start_lanes leaves them: a LaneIo per lane on a module, linked by portal; the lane
    controllers stubbed (no pass in hand). watch=False: relay boards, no loop input."""
    clock, bus = FakeClock(T0), Bus()
    lane_io = {
        ln.id: LaneIo(ln, io[ln.io.module], cfg.timeouts.barrier_pulse_ms, bus, clock, watch)
        for ln in cfg.lanes
        if ln.io.module in io
    }
    link_portals(lane_io.values())
    lanes = {ln.id: SimpleNamespace(loop_sensor=True, current_visit=None) for ln in cfg.lanes}
    return SimpleNamespace(cfg=cfg, io=io, lane_io=lane_io, lanes=lanes, clock=clock, sessions=db)


IN = CFG.lanes[0]
TWO = CFG.model_copy(  # IN-1 with a left (0) and a right (2) barrier side by side
    update={
        "lanes": [
            IN.model_copy(update={"io": IN.io.model_copy(update={"barrier_coils": [0, 2]})}),
            *CFG.lanes[1:],
        ]
    }
)


async def client(
    io: dict[str, Relay],
    cfg: Settings = CFG,
    db: async_sessionmaker[AsyncSession] | None = None,
    watch: bool = True,
) -> AsyncIterator[httpx.AsyncClient]:
    app = FastAPI()
    app.state.services = services(io, cfg, db, watch)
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
    app.state.services = services(io, cfg, db)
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


# --- hard rule 3 on the manual lowering, and Palang Darurat (design 2026-12-22) ---------------


def _reason(r: httpx.Response) -> str:
    return str(r.json()["detail"]["reason"])


async def test_perangkat_close_is_refused_onto_an_occupied_or_unreadable_loop(
    relay: Relay,
) -> None:
    """It pulsed the lowering relays straight on the module before: now LaneIo.close refuses."""
    async for http in client({"io-1": relay}, PORTAL):
        relay.inputs[PORTAL.lanes[0].io.loop_input] = True  # a truck under the barrier
        r = await http.post("/api/io/barriers/IN-1/close")
        assert (r.status_code, _reason(r)) == (409, "LOOP_OCCUPIED")
        relay.inputs.clear()
        relay.unreadable = True
        r = await http.post("/api/io/barriers/IN-1/close")
        assert (r.status_code, _reason(r)) == (409, "LOOP_UNREADABLE")
        relay.unreadable = False
        assert (await http.post("/api/io/barriers/IN-1/close")).status_code == 204
    assert relay.pulses == [(2, CFG.timeouts.barrier_pulse_ms), (4, CFG.timeouts.barrier_pulse_ms)]


def emergency(
    action: str, which: str = "both", reason: str = "Evakuasi / kebakaran"
) -> dict[str, str]:
    return {"action": action, "which": which, "reason": reason}


async def test_emergency_open_holds_close_ends_it_once_down(relay: Relay) -> None:
    async for http in client({"io-1": relay}, PORTAL):
        url = "/api/io/barriers/IN-1/emergency"
        assert (await http.post(url, json=emergency("open"), headers=H)).status_code == 204
        held = (await http.get("/api/io/barriers")).json()[0]["emergency"]
        assert held["held"] is True and held["since"].startswith("2026-12-22T03:00:00")
        assert sorted(relay.pulses) == [(1, 500), (3, 500)]

        relay.pulses.clear()
        relay.inputs[0] = True
        r = await http.post(url, json=emergency("close"), headers=H)
        assert (r.status_code, _reason(r)) == (409, "LOOP_OCCUPIED")
        assert (await http.get("/api/io/barriers")).json()[0]["emergency"]["held"] is True
        relay.inputs.clear()
        r = await http.post(url, json=emergency("close", "left"), headers=H)
        assert r.status_code == 204 and relay.pulses == [(2, 500)]
        # barrier 2 may still be up: the hold stays until both are down
        assert (await http.get("/api/io/barriers")).json()[0]["emergency"]["held"] is True
        assert (await http.post(url, json=emergency("close"), headers=H)).status_code == 204
        rows = (await http.get("/api/io/barriers")).json()
        assert rows[0]["emergency"] == {"held": False, "since": None}
        assert rows[0]["holdable"] is True


async def test_with_no_lowering_relay_an_emergency_raise_holds_nothing(relay: Relay) -> None:
    """The barrier drops by itself once the loop clears: a hold there would only mislead."""
    async for http in client({"io-1": relay}):
        r = await http.post("/api/io/barriers/IN-1/emergency", json=emergency("open"), headers=H)
        assert r.status_code == 204 and relay.pulses == [(0, 500)]
        row = (await http.get("/api/io/barriers")).json()[0]
        assert (row["holdable"], row["emergency"]["held"]) == (False, False)


async def test_emergency_needs_a_named_gate_keeper(relay: Relay) -> None:
    async for http in client({"io-1": relay}, PORTAL):
        r = await http.post("/api/io/barriers/IN-1/emergency", json=emergency("open"))
        assert (r.status_code, _reason(r)) == (422, "NO_STAFF")
    assert relay.pulses == []


async def test_a_portal_with_no_loop_lowers_only_when_confirmed(relay: Relay) -> None:
    """Relay boards: no loop to read, so the person pressing must confirm it is clear."""
    async for http in client({"io-1": relay}, PORTAL, watch=False):
        r = await http.post("/api/io/barriers/IN-1/close")
        assert (r.status_code, _reason(r)) == (409, "NO_LOOP_CONFIRM")
        url = "/api/io/barriers/IN-1/emergency"
        r = await http.post(url, json=emergency("close"), headers=H)
        assert (r.status_code, _reason(r)) == (409, "NO_LOOP_CONFIRM")
        assert relay.pulses == []
        r = await http.post("/api/io/barriers/IN-1/close?which=left&confirm_no_loop=true")
        assert r.status_code == 204 and relay.pulses == [(2, 500)]
        body = {**emergency("close", "right"), "confirm_no_loop": True}
        assert (await http.post(url, json=body, headers=H)).status_code == 204
        assert relay.pulses == [(2, 500), (4, 500)]


async def test_end_hold_ends_it_without_moving_anything(relay: Relay) -> None:
    async for http in client({"io-1": relay}, PORTAL):
        url = "/api/io/barriers/IN-1/emergency"
        await http.post(url, json=emergency("open"), headers=H)
        relay.pulses.clear()
        assert (await http.post(url, json=emergency("end_hold"), headers=H)).status_code == 204
        assert relay.pulses == []
        assert (await http.get("/api/io/barriers")).json()[0]["emergency"]["held"] is False


async def test_a_shared_portal_held_by_one_lane_is_busy_for_the_other() -> None:
    relay = Relay()
    async for http in client({"io-1": relay}, _shared()):
        await http.post("/api/io/barriers/IN-1/emergency", json=emergency("open"), headers=H)
        rows = (await http.get("/api/io/barriers")).json()
        assert [r["emergency"]["held"] for r in rows] == [True, True]  # one portal, one hold
        r = await http.post("/api/io/barriers/OUT-1/close")
        assert (r.status_code, _reason(r)) == (409, "PORTAL_BUSY")


async def test_a_perangkat_raise_leaves_the_shared_portal_free() -> None:
    relay, cfg = Relay(), _shared()
    async for http in client({"io-1": relay}, cfg):
        assert (await http.post("/api/io/barriers/IN-1/open")).status_code == 204
        assert (await http.post("/api/io/barriers/OUT-1/close")).status_code == 204
        out = next(ln for ln in cfg.lanes if ln.id == "OUT-1")
        relay.inputs[out.io.loop_input] = True  # but never onto a vehicle
        await http.post("/api/io/barriers/IN-1/open")
        r = await http.post("/api/io/barriers/OUT-1/close")
        assert (r.status_code, _reason(r)) == (409, "LOOP_OCCUPIED")


@pytest.mark.parametrize(
    ("body", "reason"),
    [
        (emergency("open", reason="x"), None),  # under REASON_MIN
        (emergency("open", reason="     "), None),  # spaces alone are no reason
        (emergency("open", reason="  x  "), None),
        (emergency("open", reason="a" * 501), None),
        (emergency("open", reason="<b>api</b>"), "UNSAFE_TEXT"),
        (emergency("lift"), None),
        (emergency("open", which="up"), None),
        ({"action": "open"}, None),  # no reason
    ],
)
async def test_emergency_refuses_a_bad_body(
    relay: Relay, body: dict[str, str], reason: str | None
) -> None:
    async for http in client({"io-1": relay}, PORTAL):
        r = await http.post("/api/io/barriers/IN-1/emergency", json=body, headers=H)
        assert r.status_code == 422
        if reason:
            assert _reason(r) == reason
    assert relay.pulses == []


async def test_emergency_lane_refusals(relay: Relay) -> None:
    async for http in client({"io-1": relay}):  # no lowering relay
        r = await http.post("/api/io/barriers/NOPE/emergency", json=emergency("open"), headers=H)
        assert (r.status_code, _reason(r)) == (404, "NO_LANE")
        r = await http.post("/api/io/barriers/IN-1/emergency", json=emergency("close"), headers=H)
        assert (r.status_code, _reason(r)) == (409, "NO_CLOSE_RELAY")
    async for http in client({}, PORTAL):  # a sim module
        r = await http.post("/api/io/barriers/IN-1/emergency", json=emergency("open"), headers=H)
        assert (r.status_code, _reason(r)) == (409, "NO_RELAY")
    async for http in client({"io-1": Relay(fail=True)}, PORTAL):
        r = await http.post("/api/io/barriers/IN-1/emergency", json=emergency("open"), headers=H)
        assert r.status_code == 502
        assert r.json()["detail"] == {"reason": "RELAY_FAILED", "fault": "UNREACHABLE"}
        assert (await http.get("/api/io/barriers")).json()[0]["emergency"]["held"] is False


async def test_a_failed_raise_keeps_a_hold_set_before_it(relay: Relay) -> None:
    async for http in client({"io-1": relay}, PORTAL):
        url = "/api/io/barriers/IN-1/emergency"
        await http.post(url, json=emergency("open"), headers=H)
        relay.fail = True
        assert (await http.post(url, json=emergency("open"), headers=H)).status_code == 502
        assert (await http.get("/api/io/barriers")).json()[0]["emergency"]["held"] is True


async def test_every_press_is_a_barrier_gate_event(
    db: async_sessionmaker[AsyncSession], relay: Relay, caplog: pytest.LogCaptureFixture
) -> None:
    headers = {"x-staff-id": str(STAFF)}
    async for http in client({"io-1": relay}, PORTAL, db):
        url = "/api/io/barriers/IN-1/emergency"
        await http.post(url, json=emergency("open", "left"), headers=headers)
        relay.inputs[0] = True
        await http.post(url, json=emergency("close"), headers=headers)
        await http.post(url, json=emergency("end_hold"), headers=headers)
        await http.post("/api/io/barriers/IN-1/close")  # Perangkat, nobody named
    async with db() as s:
        rows = (await s.scalars(select(GateEvent).order_by(GateEvent.created_at))).all()
    assert [(r.type, r.attempt_id, r.visit_id) for r in rows] == [("BARRIER", None, None)] * 4
    assert [r.payload for r in rows] == [
        {
            "source": "EMERGENCY",
            "action": "open",
            "which": "left",
            "reason": "Evakuasi / kebakaran",
            "result": "done",
            "staff_id": str(STAFF),
        },
        {
            "source": "EMERGENCY",
            "action": "close",
            "which": "both",
            "reason": "Evakuasi / kebakaran",
            "result": "LOOP_OCCUPIED",
            "staff_id": str(STAFF),
        },
        {
            "source": "EMERGENCY",
            "action": "end_hold",
            "which": "both",
            "reason": "Evakuasi / kebakaran",
            "result": "done",
            "staff_id": str(STAFF),
        },
        {
            "source": "PERANGKAT",
            "action": "close",
            "which": "both",
            "result": "LOOP_OCCUPIED",
            "staff_id": None,
        },
    ]
    assert "from EMERGENCY" in caplog.text and "not recorded" not in caplog.text

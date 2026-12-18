"""POST /devices/loop (SPEC-EDGE §7): the ESP32 board pushes a loop change with its own X-Key,
past the web app's sign-in; the lane on that loop never lowers its barrier onto the vehicle."""

from collections.abc import AsyncIterator
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest
from helpers import ListSource, Scripted
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from test_io_esp32 import LoopBoard

from spbe_edge.api.app import create_app
from spbe_edge.api.deps import Services
from spbe_edge.bus import Bus
from spbe_edge.clock import FakeClock
from spbe_edge.config import load_config
from spbe_edge.devices.camera import CameraRegistry
from spbe_edge.devices.io import LaneIo
from spbe_edge.devices.io_esp32 import Esp32HttpRelay

CFG = load_config(Path(__file__).parents[1] / "config.example.yaml")
Sessions = async_sessionmaker[AsyncSession]
URL = "/api/devices/loop"


@pytest.fixture
def board(monkeypatch: pytest.MonkeyPatch) -> LoopBoard:
    return LoopBoard(monkeypatch)


@pytest.fixture
async def edge(
    db: Sessions, face_key: bytes, board: LoopBoard
) -> AsyncIterator[tuple[httpx.AsyncClient, Esp32HttpRelay]]:
    svc = Services(
        cfg=CFG,
        sessions=db,
        face=Scripted({}).engine(),
        cameras=CameraRegistry(lambda _cfg: ListSource([])),
        face_key=face_key,
    )
    relay = Esp32HttpRelay("10.42.0.37", 80, "rahasia", loops=2, clock=lambda: 100.0)
    svc.io["relay-wifi"] = relay
    await relay.read_input(1)  # the board's first answer, "10"
    transport = httpx.ASGITransport(app=create_app(svc))
    async with httpx.AsyncClient(transport=transport, base_url="http://edge") as http:
        yield http, relay


async def test_a_pushed_change_counts_at_once(
    edge: tuple[httpx.AsyncClient, Esp32HttpRelay],
) -> None:
    http, relay = edge
    event = {"loop": 2, "detected": True}

    first = await http.post(URL, json=event, headers={"X-Key": "rahasia"})
    again = await http.post(URL, json=event, headers={"X-Key": "rahasia"})  # a retried push

    assert (first.status_code, again.status_code) == (204, 204)
    assert [await relay.read_input(1), await relay.read_input(2)] == [True, True]


async def test_a_push_needs_the_key_a_wired_loop_and_nothing_else(
    edge: tuple[httpx.AsyncClient, Esp32HttpRelay],
) -> None:
    http, relay = edge
    ok = {"loop": 1, "detected": False}

    none = await http.post(URL, json=ok)
    wrong = await http.post(URL, json=ok, headers={"X-Key": "salah"})
    unwired = await http.post(URL, json={"loop": 3, "detected": True}, headers={"X-Key": "rahasia"})
    extra = await http.post(URL, json={**ok, "lane": "IN-1"}, headers={"X-Key": "rahasia"})

    assert [r.status_code for r in (none, wrong, unwired, extra)] == [401, 401, 422, 422]
    assert none.json()["detail"]["reason"] == "BAD_KEY"
    assert unwired.json()["detail"]["reason"] == "UNKNOWN_LOOP"
    assert await relay.read_input(1) is True  # nothing refused changed the loop


async def test_the_barrier_stays_up_while_the_board_says_occupied(board: LoopBoard) -> None:
    lane = CFG.lanes[0].model_copy(
        update={"io": CFG.lanes[0].io.model_copy(update={"loop_input": 1, "barrier_coils": [1]})}
    )
    relay = Esp32HttpRelay("10.42.0.37", 80, "rahasia", loops=2, clock=lambda: 100.0)
    lane_io = LaneIo(lane, relay, 500, Bus(), FakeClock(datetime(2026, 12, 18, tzinfo=UTC)))

    refused = await lane_io.close()  # "10": a vehicle on loop 1
    relay.loop_event(1, False)
    closed = await lane_io.close()

    assert (refused, closed) == (False, True)

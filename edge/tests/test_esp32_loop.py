"""The ESP32 board's loops (devices/io_esp32.py, devices/esp32_loop.py): pushed over the hotspot
with the board's own X-Key, asked less often while the board is down, and asked afresh before a
barrier lowers onto the vehicle."""

import asyncio
import json
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest
from test_io_esp32 import LoopBoard

from spbe_edge.bus import Bus
from spbe_edge.clock import FakeClock
from spbe_edge.config import load_config
from spbe_edge.devices import io_esp32
from spbe_edge.devices.esp32_loop import PATH, Esp32LoopDoor, apply
from spbe_edge.devices.io import LaneIo
from spbe_edge.devices.io_esp32 import BoardDown, Esp32HttpRelay
from spbe_edge.sim.esp32 import FakeBoard

CFG = load_config(Path(__file__).parents[1] / "config.example.yaml")


@pytest.fixture
def board(monkeypatch: pytest.MonkeyPatch) -> LoopBoard:
    return LoopBoard(monkeypatch)


def relay(now: list[float]) -> Esp32HttpRelay:
    return Esp32HttpRelay("10.42.0.37", 80, "rahasia", loops=2, clock=lambda: now[0])


def push(loop: object, detected: object) -> str:
    return json.dumps({"loop": loop, "detected": detected})


async def test_a_push_counts_at_once_and_a_repeat_is_harmless(board: LoopBoard) -> None:
    r = relay([100.0])
    await r.read_input(1)  # the board's first answer, "10"

    first = apply([r], "rahasia", push(2, True))
    again = apply([r], "rahasia", push(2, True))  # a retried push

    assert (first, again) == ((204, ""), (204, ""))
    assert [await r.read_input(1), await r.read_input(2)] == [True, True]


async def test_a_push_needs_the_key_a_wired_loop_and_nothing_else(board: LoopBoard) -> None:
    r = relay([100.0])
    await r.read_input(1)

    answers = [
        apply([r], None, push(1, False)),
        apply([r], "salah", push(1, False)),
        apply([r], "rahasia", push(3, True)),
        apply([r], "rahasia", json.dumps({"loop": 1, "detected": False, "lane": "IN-1"})),
        apply([r], "rahasia", push("1", "true")),  # strings are not a loop number or a bool
        apply([r], "rahasia", "loop=1"),
        apply([Esp32HttpRelay("h", 80, None, loops=2)], "", push(1, False)),  # a board with no key
    ]

    assert [a[0] for a in answers] == [401, 401, 400, 400, 400, 400, 401]
    assert answers[2][1] == "UNKNOWN_LOOP"
    assert await r.read_input(1) is True  # nothing refused changed the loop


async def test_the_door_answers_over_http_and_logs_each_push(board: LoopBoard) -> None:
    r = relay([100.0])
    await r.read_input(1)
    door = Esp32LoopDoor([r], "127.0.0.1", 0)
    task = asyncio.create_task(door.run())
    try:
        await asyncio.wait_for(door.ready.wait(), 5)
        port = _port(door)
        url = f"http://127.0.0.1:{port}"
        async with httpx.AsyncClient(transport=httpx.AsyncHTTPTransport()) as http:
            ok = await http.post(url + PATH, content=push(1, False), headers={"X-Key": "rahasia"})
            bad = await http.post(url + PATH, content=push(1, True), headers={"X-Key": "salah"})
            other = await http.get(url + "/")
    finally:
        task.cancel()

    assert (ok.status_code, bad.status_code, other.status_code) == (204, 401, 404)
    assert bad.json() == {"reason": "BAD_KEY"}
    assert await r.read_input(1) is False
    inbound = [(e.text, e.ok) for e in r.traffic.entries() if e.direction == "in"]
    assert inbound == [
        ("GET /", True),
        (f"POST {PATH} {push(1, True)}", False),
        (f"POST {PATH} {push(1, False)}", True),
    ]
    assert all("rahasia" not in e.text for e in r.traffic.entries())


def _port(door: Esp32LoopDoor) -> int:
    server = door._server
    assert server is not None
    return int(server.sockets[0].getsockname()[1])


async def test_a_board_that_stops_answering_is_asked_less_and_less(board: LoopBoard) -> None:
    now = [100.0]
    r = relay(now)
    await r.read_input(1)
    board.up, now[0] = False, now[0] + io_esp32.POLL_S

    with pytest.raises(httpx.HTTPError):
        await r.read_input(1)  # asked, no answer: the lane counts the loop as unreadable
    asked = board.loops_asked()
    now[0] += io_esp32.POLL_S - 1
    with pytest.raises(BoardDown):
        await r.read_input(1)  # within the back-off: not asked
    assert board.loops_asked() == asked
    now[0] += 1
    with pytest.raises(httpx.HTTPError):
        await r.read_input(1)  # asked again, still down: now it waits twice as long
    now[0] += io_esp32.POLL_S * 2 - 1
    with pytest.raises(BoardDown):
        await r.read_input(1)

    board.up = True
    assert await r.read_input_now(1) is True  # a barrier close asks at once, back-off or not
    assert r.ok and await r.read_input(2) is False


async def test_a_push_ends_the_back_off(board: LoopBoard) -> None:
    now = [100.0]
    r = relay(now)
    await r.read_input(1)
    board.up, now[0] = False, now[0] + io_esp32.POLL_S
    with pytest.raises(httpx.HTTPError):
        await r.read_input(1)

    board.up = True
    r.loop_event(1, False)  # the board is back on the WiFi

    assert await r.read_input(1) is True  # the poll asks again at once: "10"


async def test_two_lanes_on_one_loop_ask_the_board_once(board: LoopBoard) -> None:
    r = relay([100.0])
    await asyncio.gather(r.read_input(1), r.read_input(1))
    assert board.loops_asked() == 1


async def test_the_barrier_lowers_only_on_the_loop_read_this_moment(board: LoopBoard) -> None:
    lane = CFG.lanes[0].model_copy(
        update={"io": CFG.lanes[0].io.model_copy(update={"loop_input": 1, "barrier_coils": [1]})}
    )
    now = [100.0]
    r = relay(now)
    lane_io = LaneIo(lane, r, 500, Bus(), FakeClock(datetime(2026, 12, 20, tzinfo=UTC)))
    board.state = "00"
    await r.read_input(1)  # cached clear, within POLL_S
    board.state = "10"  # the truck rolled back onto the loop since

    refused = await lane_io.close()
    board.state = "00"
    closed = await lane_io.close()

    assert (refused, closed) == ("LOOP_OCCUPIED", None)
    assert board.loops_asked() == 3  # each close asked the board itself


async def test_the_whole_chain_with_a_fake_board_over_real_sockets() -> None:
    """sim/esp32.py over TCP: its pushes reach the door, a close reads it afresh and lowers both
    barriers of the shared gate only once the loop is clear; off the WiFi, polls back off."""
    fake = FakeBoard(loops=2, key="rahasia")
    board_srv = await asyncio.start_server(fake.serve, "127.0.0.1", 0)
    now = [100.0]
    r = Esp32HttpRelay("127.0.0.1", _port_of(board_srv), "rahasia", loops=2, clock=lambda: now[0])
    door = Esp32LoopDoor([r], "127.0.0.1", 0)
    task = asyncio.create_task(door.run())
    await asyncio.wait_for(door.ready.wait(), 5)
    fake.push_url = f"http://127.0.0.1:{_port(door)}{PATH}"
    io = CFG.lanes[0].io.model_copy(
        update={"module": "relay-wifi", "barrier_coils": [1, 3], "close_coils": [2, 4]}
    )
    lane = CFG.lanes[0].model_copy(update={"io": io.model_copy(update={"loop_input": 1})})
    lane_io = LaneIo(lane, r, 500, Bus(), FakeClock(datetime(2026, 12, 20, tzinfo=UTC)))
    try:
        assert await r.read_input(1) is False
        pushed = await fake.set_loop(1, True)  # a truck on the gate loop
        cached = await r.read_input(1)  # within POLL_S: the push, not a GET
        refused = await lane_io.close()
        await fake.set_loop(1, False)
        closed = await lane_io.close()
        fake.up, now[0] = False, now[0] + io_esp32.POLL_S
        with pytest.raises(httpx.HTTPError):
            await r.read_input(1)
        with pytest.raises(BoardDown):
            await r.read_input(1)
    finally:
        task.cancel()
        board_srv.close()

    assert (pushed, cached, refused, closed) == (204, True, "LOOP_OCCUPIED", None)
    first, second = (fake.seen.index(f"POST /cmd c=pulse+{n}+500") for n in (2, 4))
    assert "GET /loop" in fake.seen[first:second]  # asked again before the second arm


def _port_of(server: asyncio.Server) -> int:
    return int(server.sockets[0].getsockname()[1])

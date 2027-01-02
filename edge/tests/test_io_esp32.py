"""The ESP32 relay board on the gate WiFi (devices/io_esp32.py), its HTTP faked."""

import asyncio
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs

import httpx
import pytest
import yaml
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from spbe_edge.config import IoModuleConfig, load_config
from spbe_edge.db.models import BarrierRelays
from spbe_edge.devices import io_check, io_esp32
from spbe_edge.devices.io_build import build, has_loop
from spbe_edge.devices.io_esp32 import Esp32HttpRelay

EXAMPLE = Path(__file__).parents[1] / "config.example.yaml"


def form(req: httpx.Request) -> str:
    """The command the driver sent, from its form body c=..."""
    assert req.headers["content-type"] == "application/x-www-form-urlencoded"
    return parse_qs(req.content.decode(), keep_blank_values=True)["c"][0]


@pytest.fixture
def board(monkeypatch: pytest.MonkeyPatch) -> list[httpx.Request]:
    """Every request the driver sends; the board always answers relay 1 on."""
    seen: list[httpx.Request] = []

    def answer(req: httpx.Request) -> httpx.Response:
        seen.append(req)
        return httpx.Response(200, text="1000\r\n")

    real = httpx.AsyncClient

    def fake(**kw: object) -> httpx.AsyncClient:
        return real(transport=httpx.MockTransport(answer), timeout=io_esp32.TIMEOUT_S)

    monkeypatch.setattr(httpx, "AsyncClient", fake)
    return seen


async def test_pulse_asks_the_board_to_time_it(board: list[httpx.Request]) -> None:
    relay = Esp32HttpRelay("10.42.0.37", 80, "rahasia")
    await relay.pulse(1, 500)
    req = board[0]
    assert req.method == "POST" and req.url.path == "/cmd"
    assert form(req) == "pulse 1 500" and req.headers["x-key"] == "rahasia"
    assert relay.ok and relay.relays == "1000"


async def test_set_coil_and_status(board: list[httpx.Request]) -> None:
    relay = Esp32HttpRelay("10.42.0.37", 80)
    await relay.set_coil(2, False)
    assert await relay.status() == "1000"
    assert [form(r) for r in board] == ["off 2", ""]
    assert "x-key" not in board[0].headers


async def test_refuses_a_bad_relay_or_pulse(board: list[httpx.Request]) -> None:
    relay = Esp32HttpRelay("10.42.0.37", 80)
    for coil, ms in [(0, 500), (5, 500), (1, 20), (1, 20000)]:
        with pytest.raises(ValueError):
            await relay.pulse(coil, ms)
    assert board == []


async def test_a_dead_or_odd_board_is_not_ok(monkeypatch: pytest.MonkeyPatch) -> None:
    real = httpx.AsyncClient

    def odd(req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text="<html>login</html>")

    def down(req: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("no route to host")

    for answer in (odd, down):

        def fake(answer: object = answer, **kw: object) -> httpx.AsyncClient:
            return real(transport=httpx.MockTransport(answer))  # type: ignore[arg-type]

        monkeypatch.setattr(httpx, "AsyncClient", fake)
        relay = Esp32HttpRelay("10.42.0.37", 80)
        relay.ok = True
        assert await relay.status() is None and relay.ok is False
        with pytest.raises((ValueError, httpx.HTTPError)):
            await relay.pulse(1, 500)


def test_build_reads_the_key_from_its_env_var(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SPBE_RELAY_KEY", "k1")
    mod = IoModuleConfig(
        id="r", driver="esp32_http", host="10.42.0.37", port=80, unit=0, key_env="SPBE_RELAY_KEY"
    )
    relay = build(mod)
    assert isinstance(relay, Esp32HttpRelay) and relay.key == "k1" and not has_loop(relay, 1)


def portal_config(tmp_path: Path, db_url: str | None = None, loops: int = 0) -> str:
    """IN-1 and OUT-1 through one portal on the ESP32: raise 1 and 3, lower 2 and 4; loops 1
    and 2 wired when loops=2."""
    data = yaml.safe_load(EXAMPLE.read_text(encoding="utf-8"))
    if db_url:
        data["db"]["url"] = db_url
    data["devices"]["io_modules"] = [
        {
            "id": "relay-wifi",
            "driver": "esp32_http",
            "host": "10.42.0.37",
            "port": 80,
            "unit": 0,
            "loops": loops,
        }
    ]
    for lane, loop in zip(data["lanes"], (1, 2), strict=True):
        lane["io"] = {
            "module": "relay-wifi",
            "barrier_coils": [1, 3],
            "close_coils": [2, 4],
            "loop_input": loop,
        }
    path = tmp_path / "config.yaml"
    path.write_text(yaml.safe_dump(data), encoding="utf-8")
    return str(path)


async def test_io_check_close_pulses_the_lowering_relays(
    board: list[httpx.Request], tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    config = portal_config(tmp_path)  # no loop wired: a lowering only with --force
    both = await io_check.check(config, None, watch=False, close_lane="IN-1", force=True)
    left = await io_check.check(
        config, None, watch=False, which="left", close_lane="OUT-1", force=True
    )
    raised = await io_check.check(config, "IN-1", watch=False, which="right")

    assert (both, left, raised) == (0, 0, 0)
    assert sorted(form(r) for r in board[:2]) == ["pulse 2 500", "pulse 4 500"]
    assert [form(r) for r in board[2:]] == ["pulse 2 500", "pulse 3 500"]
    assert "IN-1: coil 2, 4 dipulse 500 ms" in capsys.readouterr().out


async def test_io_check_uses_the_relays_saved_on_the_palang_tab(
    board: list[httpx.Request],
    tmp_path: Path,
    db: async_sessionmaker[AsyncSession],
    pg_url: str,
) -> None:
    async with db.begin() as s:
        for lane in ("IN-1", "OUT-1"):  # Vicki's board 2026-12-18: 2 up 1, 4 up 2, 3 down both
            s.add(BarrierRelays(lane_id=lane, barrier_coils=[2, 4], close_coils=[3, 3]))
    config = portal_config(tmp_path, pg_url)

    assert await io_check.check(config, None, watch=False, close_lane="IN-1", force=True) == 0
    assert await io_check.check(config, "IN-1", watch=False, which="left") == 0
    assert [form(r) for r in board] == ["pulse 3 500", "pulse 2 500"]


async def test_io_check_close_refuses_unless_every_loop_of_the_portal_reads_clear(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """--close reads IN-1's and OUT-1's loops (one portal) first; --force skips that."""
    loops = LoopBoard(monkeypatch)
    blind = portal_config(tmp_path)
    assert await io_check.check(blind, None, watch=False, close_lane="IN-1") == 1
    assert loops.seen == [] and "pakai --force" in capsys.readouterr().out
    wired = portal_config(tmp_path, loops=2)

    def pulses() -> list[str]:
        return [form(r) for r in loops.seen if r.url.path == "/cmd"]

    loops.state = "01"  # a truck on OUT-1's loop, under the shared barriers
    assert await io_check.check(str(wired), None, watch=False, close_lane="IN-1") == 1
    assert pulses() == [] and "OUT-1: loop ADA kendaraan" in capsys.readouterr().out
    loops.up = False
    assert await io_check.check(str(wired), None, watch=False, close_lane="IN-1") == 1
    assert pulses() == [] and "GAGAL dibaca" in capsys.readouterr().out
    loops.up, loops.state = True, "00"
    assert await io_check.check(str(wired), None, watch=False, close_lane="IN-1") == 0
    assert sorted(pulses()) == ["pulse 2 500", "pulse 4 500"]


async def test_io_check_close_refuses_a_lane_with_no_lowering_relay(
    board: list[httpx.Request], tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    data = yaml.safe_load(EXAMPLE.read_text(encoding="utf-8"))
    data["devices"]["io_modules"][0]["driver"] = "esp32_http"
    path = tmp_path / "config.yaml"
    path.write_text(yaml.safe_dump(data), encoding="utf-8")

    assert await io_check.check(str(path), None, watch=False, close_lane="IN-1") == 1
    assert board == [] and "tidak punya relay turun" in capsys.readouterr().out


def test_io_check_which_names_barrier_1_and_2_and_keeps_kiri_kanan() -> None:
    assert io_check.WHICH["1"] == io_check.WHICH["kiri"] == "left"
    assert io_check.WHICH["2"] == io_check.WHICH["kanan"] == "right"
    assert io_check.WHICH["keduanya"] == "both"


class LoopBoard:
    """A board with two loops: GET /loop answers `state`, every request is kept."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.state, self.up, self.seen = "10", True, list[httpx.Request]()
        real = httpx.AsyncClient

        def answer(req: httpx.Request) -> httpx.Response:
            self.seen.append(req)
            if not self.up:
                raise httpx.ConnectError("no route to host")
            return httpx.Response(200, text=self.state if req.url.path == "/loop" else "0000")

        def client(**kw: Any) -> httpx.AsyncClient:  # a test's own client keeps its transport
            return real(**kw) if "transport" in kw else real(transport=httpx.MockTransport(answer))

        monkeypatch.setattr(httpx, "AsyncClient", client)

    def loops_asked(self) -> int:
        return sum(r.url.path == "/loop" for r in self.seen)


@pytest.fixture
def loops(monkeypatch: pytest.MonkeyPatch) -> LoopBoard:
    return LoopBoard(monkeypatch)


def relay_with_loops(now: list[float]) -> Esp32HttpRelay:
    return Esp32HttpRelay("10.42.0.37", 80, "rahasia", loops=2, clock=lambda: now[0])


async def test_the_loops_are_asked_at_most_every_poll(loops: LoopBoard) -> None:
    now = [100.0]
    relay = relay_with_loops(now)

    first = [await relay.read_input(1), await relay.read_input(2)]
    loops.state, now[0] = "01", now[0] + io_esp32.POLL_S
    later = [await relay.read_input(1), await relay.read_input(2)]

    assert (first, later) == ([True, False], [False, True])
    assert loops.loops_asked() == 2 and loops.seen[0].method == "GET"
    assert loops.seen[0].headers["x-key"] == "rahasia"


async def test_a_push_counts_at_once_and_an_older_answer_does_not_undo_it(loops: LoopBoard) -> None:
    now = [100.0]
    relay = relay_with_loops(now)
    await relay.read_input(1)  # "10"

    relay.loop_event(1, False)
    pushed = await relay.read_input(1)
    relay.loop_event(2, True)
    now[0] += io_esp32.POLL_S  # the board's answer "10" was asked before the push below landed
    relay._event_at = now[0] + 1

    assert pushed is False
    assert [await relay.read_input(1), await relay.read_input(2)] == [False, True]


async def test_an_unreachable_board_leaves_its_loop_unreadable(loops: LoopBoard) -> None:
    now = [100.0]
    relay = relay_with_loops(now)
    await relay.read_input(1)
    loops.up, now[0] = False, now[0] + io_esp32.POLL_S

    with pytest.raises(httpx.HTTPError):
        await relay.read_input(1)  # the lane counts it as occupied: no close (io.py)
    assert relay.ok is False


async def test_only_wired_loops_and_the_board_key_count(loops: LoopBoard) -> None:
    relay = relay_with_loops([100.0])
    for idx in (0, 3):
        with pytest.raises(ValueError):
            await relay.read_input(idx)
    assert relay.accepts("rahasia") and not relay.accepts("salah")
    assert not Esp32HttpRelay("10.42.0.37", 80, None, loops=2).accepts("")
    assert has_loop(relay, 2) and not has_loop(relay, 3)


def test_a_lane_loop_must_be_one_the_board_has(tmp_path: Path) -> None:
    data = yaml.safe_load(Path(portal_config(tmp_path)).read_text(encoding="utf-8"))
    data["devices"]["io_modules"][0]["loops"] = 2
    data["lanes"][1]["io"]["loop_input"] = 3
    path = tmp_path / "bad.yaml"
    path.write_text(yaml.safe_dump(data), encoding="utf-8")

    with pytest.raises(ValueError, match="loop_input must be 1..2"):
        load_config(path)


def test_in_and_out_on_one_portal_may_share_the_gate_loop_no_other_lanes(tmp_path: Path) -> None:
    data = yaml.safe_load(Path(portal_config(tmp_path)).read_text(encoding="utf-8"))
    data["devices"]["io_modules"][0]["loops"] = 2
    for lane in data["lanes"]:
        lane["io"]["loop_input"] = 1  # pc-spbe-01: one loop under the one gate
    shared = tmp_path / "shared.yaml"
    shared.write_text(yaml.safe_dump(data), encoding="utf-8")
    data["lanes"][0]["io"].update(barrier_coils=[1], close_coils=[2])  # a gate each
    data["lanes"][1]["io"].update(barrier_coils=[3], close_coils=[4])
    apart = tmp_path / "apart.yaml"
    apart.write_text(yaml.safe_dump(data), encoding="utf-8")

    assert [ln.io.loop_input for ln in load_config(shared).lanes] == [1, 1]
    with pytest.raises(ValueError, match="duplicate lane \\(module, loop_input\\)"):
        load_config(apart)


# --- A5-F2: nothing the board does not answer may hold up the barrier or hide a push


async def test_a_command_does_not_wait_behind_a_poll_without_an_answer(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The poll gives way, goes again after the command, and is no outage."""
    seen: list[str] = []
    real, hang = httpx.AsyncClient, [True]

    async def answer(req: httpx.Request) -> httpx.Response:
        seen.append(req.url.path)
        if req.url.path == "/loop" and hang:
            hang.pop()
            await asyncio.Event().wait()
        return httpx.Response(200, text="00" if req.url.path == "/loop" else "1000")

    monkeypatch.setattr(
        httpx, "AsyncClient", lambda **kw: real(transport=httpx.MockTransport(answer))
    )
    relay = relay_with_loops([100.0])
    relay.ok = True
    poll = asyncio.create_task(relay.read_input_now(1))
    await asyncio.sleep(0.05)  # on its way
    async with asyncio.timeout(1):
        await relay.pulse(1, 500)
        assert await poll is False

    assert seen == ["/loop", "/cmd", "/loop"] and relay.ok
    assert [e.text for e in relay.traffic.entries() if not e.ok] == []


async def test_a_push_is_seen_while_a_poll_hangs(monkeypatch: pytest.MonkeyPatch) -> None:
    real, now = httpx.AsyncClient, [100.0]
    hang = asyncio.Event()

    async def answer(req: httpx.Request) -> httpx.Response:
        if hang.is_set():
            await asyncio.Event().wait()
        return httpx.Response(200, text="00")

    monkeypatch.setattr(
        httpx, "AsyncClient", lambda **kw: real(transport=httpx.MockTransport(answer))
    )
    relay = relay_with_loops(now)
    await relay.read_input(1)
    hang.set()
    now[0] += 2 * io_esp32.POLL_S  # the last answer is old
    poll = asyncio.create_task(relay.read_input_now(1))
    await asyncio.sleep(0.01)
    relay.loop_event(1, True)
    async with asyncio.timeout(1):
        assert await relay.read_input(1) is True
    poll.cancel()


async def test_an_occupied_loop_is_asked_every_second(loops: LoopBoard) -> None:
    """A lost push "clear" must not stretch a person's second into a truck's three."""
    now = [100.0]
    relay = relay_with_loops(now)
    await relay.read_input(1)  # "10"
    loops.state, now[0] = "00", now[0] + io_esp32.POLL_OCCUPIED_S
    assert await relay.read_input(1) is False

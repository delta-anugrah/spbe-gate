"""The ESP32 relay board on the gate WiFi (devices/io_esp32.py), its HTTP faked."""

import asyncio
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import parse_qs

import httpx
import pytest
import yaml

from spbe_edge.config import IoModuleConfig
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
    assert isinstance(relay, Esp32HttpRelay) and relay._key == "k1" and not has_loop(relay)


def portal_config(tmp_path: Path) -> str:
    """IN-1 and OUT-1 through one portal on the ESP32: raise 1 and 3, lower 2 and 4."""
    data = yaml.safe_load(EXAMPLE.read_text(encoding="utf-8"))
    data["devices"]["io_modules"] = [
        {"id": "relay-wifi", "driver": "esp32_http", "host": "10.42.0.37", "port": 80, "unit": 0}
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
    config = portal_config(tmp_path)
    both = await io_check.check(config, None, watch=False, close_lane="IN-1")
    left = await io_check.check(config, None, watch=False, which="left", close_lane="OUT-1")
    raised = await io_check.check(config, "IN-1", watch=False, which="right")

    assert (both, left, raised) == (0, 0, 0)
    assert sorted(form(r) for r in board[:2]) == ["pulse 2 500", "pulse 4 500"]
    assert [form(r) for r in board[2:]] == ["pulse 2 500", "pulse 3 500"]
    assert "IN-1: coil 2, 4 dipulse 500 ms" in capsys.readouterr().out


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


@dataclass
class Inputs:
    seen: list[str]  # the commands sent
    answer: str = "10\r\n"  # to `in`: input 1 occupied, input 2 clear; "timeout": none


@pytest.fixture
def inputs(monkeypatch: pytest.MonkeyPatch) -> Inputs:
    board = Inputs([])
    real = httpx.AsyncClient

    def answer(req: httpx.Request) -> httpx.Response:
        board.seen.append(form(req))
        if board.seen[-1] != "in":
            return httpx.Response(200, text="0000")
        if board.answer == "timeout":
            raise httpx.ReadTimeout("board too slow")
        return httpx.Response(200, text=board.answer)

    def fake(**kw: object) -> httpx.AsyncClient:
        return real(transport=httpx.MockTransport(answer))

    monkeypatch.setattr(httpx, "AsyncClient", fake)
    return board


async def test_read_input_reads_the_loop_input_1_first(inputs: Inputs) -> None:
    relay = Esp32HttpRelay("10.42.0.37", 80, inputs=2)
    assert await relay.read_input(1) is True
    assert await relay.read_input(2) is False
    assert inputs.seen == ["in"] and relay.ok  # one request for both, within SHARE_S


async def test_lanes_polling_together_share_one_request(
    inputs: Inputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    now = [100.0]
    monkeypatch.setattr(io_esp32, "monotonic", lambda: now[0])
    relay = Esp32HttpRelay("10.42.0.37", 80, inputs=1)
    got = await asyncio.gather(relay.read_input(1), relay.read_input(1))
    now[0] += io_esp32.SHARE_S + 0.01  # the next poll window
    again = await relay.read_input(1)
    assert list(got) == [True, True] and again is True
    assert inputs.seen == ["in", "in"]


async def test_a_fresh_read_never_takes_the_shared_answer(inputs: Inputs) -> None:
    relay = Esp32HttpRelay("10.42.0.37", 80, inputs=1)
    assert await relay.read_input(1) is True
    assert await relay.read_input(1, fresh=True) is True  # a close's safety read
    assert inputs.seen == ["in", "in"]


async def test_the_shared_answer_is_timed_when_it_arrives(monkeypatch: pytest.MonkeyPatch) -> None:
    now, seen = [100.0], []
    monkeypatch.setattr(io_esp32, "monotonic", lambda: now[0])
    real = httpx.AsyncClient

    def slow(req: httpx.Request) -> httpx.Response:
        seen.append(form(req))
        now[0] += 0.5  # the board took 500 ms to answer
        return httpx.Response(200, text="1")

    def fake(**kw: object) -> httpx.AsyncClient:
        return real(transport=httpx.MockTransport(slow))

    monkeypatch.setattr(httpx, "AsyncClient", fake)
    relay = Esp32HttpRelay("10.42.0.37", 80, inputs=1)
    assert await relay.read_input(1) is True
    assert await relay.read_input(1) is True  # right after the answer: shared
    assert seen == ["in"]


@pytest.mark.parametrize("answer", ["1", "<html>login</html>", "", "12", "timeout"])
async def test_an_odd_or_slow_answer_is_unreadable(inputs: Inputs, answer: str) -> None:
    inputs.answer = answer
    relay = Esp32HttpRelay("10.42.0.37", 80, inputs=2)
    relay.ok = True
    with pytest.raises((ValueError, httpx.HTTPError)):
        await relay.read_input(1)
    with pytest.raises((ValueError, httpx.HTTPError)):
        await relay.read_input(2)  # the same failure, shared: no second request
    assert relay.ok is False and inputs.seen == ["in"]


async def test_read_input_refuses_an_input_the_board_lacks(inputs: Inputs) -> None:
    relay = Esp32HttpRelay("10.42.0.37", 80, inputs=2)
    for idx in (0, 3):
        with pytest.raises(ValueError):
            await relay.read_input(idx)
    with pytest.raises(NotImplementedError):
        await Esp32HttpRelay("10.42.0.37", 80).read_input(1)  # no inputs: today's firmware
    assert inputs.seen == []


def test_build_with_inputs_gives_the_lane_a_loop() -> None:
    mod = IoModuleConfig(id="r", driver="esp32_http", host="10.42.0.37", port=80, unit=0, inputs=1)
    relay = build(mod)
    assert isinstance(relay, Esp32HttpRelay) and relay.inputs == 1 and has_loop(relay)


def shared_loop_config(tmp_path: Path) -> str:
    """portal_config with one loop under the portal (ESP32 input 1), for IN-1 and OUT-1."""
    path = Path(portal_config(tmp_path))
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    data["devices"]["io_modules"][0]["inputs"] = 1
    for lane in data["lanes"]:
        lane["io"]["loop_input"] = 1
    path.write_text(yaml.safe_dump(data), encoding="utf-8")
    return str(path)


async def test_io_check_prints_the_shared_esp32_loop(
    inputs: Inputs, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert await io_check.check(shared_loop_config(tmp_path), None, watch=False) == 0
    out = capsys.readouterr().out
    assert "IN-1: loop input 1 ADA kendaraan" in out and "OUT-1: loop input 1 ADA kendaraan" in out

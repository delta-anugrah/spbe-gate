"""The ESP32 relay board on the gate WiFi (devices/io_esp32.py), its HTTP faked."""

from urllib.parse import parse_qs

import httpx
import pytest

from spbe_edge.config import IoModuleConfig
from spbe_edge.devices import io_esp32
from spbe_edge.devices.io_build import build, has_loop
from spbe_edge.devices.io_esp32 import Esp32HttpRelay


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

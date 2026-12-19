"""The ESP32 relay board on the gate WiFi (devices/io_esp32.py), its HTTP faked."""

from pathlib import Path
from urllib.parse import parse_qs

import httpx
import pytest
import yaml
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from spbe_edge.config import IoModuleConfig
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
    assert isinstance(relay, Esp32HttpRelay) and relay._key == "k1" and not has_loop(relay)


def portal_config(tmp_path: Path, db_url: str | None = None) -> str:
    """IN-1 and OUT-1 through one portal on the ESP32: raise 1 and 3, lower 2 and 4."""
    data = yaml.safe_load(EXAMPLE.read_text(encoding="utf-8"))
    if db_url:
        data["db"]["url"] = db_url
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

    assert await io_check.check(config, None, watch=False, close_lane="IN-1") == 0
    assert await io_check.check(config, "IN-1", watch=False, which="left") == 0
    assert [form(r) for r in board] == ["pulse 3 500", "pulse 2 500"]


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

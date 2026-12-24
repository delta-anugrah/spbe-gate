"""The Palang tab's ESP32 traffic (devices/esp32_traffic.py, api/esp32_traffic.py): commands and
answers out, the inbox in."""

import asyncio
from collections.abc import AsyncIterator
from types import SimpleNamespace

import httpx
import pytest
from fastapi import FastAPI

from spbe_edge.api import esp32_traffic
from spbe_edge.devices import io_esp32
from spbe_edge.devices.esp32_traffic import MAX_ENTRIES, MAX_TEXT, Esp32Inbox, Traffic
from spbe_edge.devices.io_esp32 import Esp32HttpRelay


def _board(monkeypatch: pytest.MonkeyPatch, answers: list[str | Exception]) -> None:
    """The board answers these in turn; an exception is raised instead."""

    def answer(req: httpx.Request) -> httpx.Response:
        a = answers.pop(0)
        if isinstance(a, Exception):
            raise a
        return httpx.Response(200, text=a)

    real = httpx.AsyncClient

    def fake(**kw: object) -> httpx.AsyncClient:
        return real(transport=httpx.MockTransport(answer), timeout=io_esp32.TIMEOUT_S)

    monkeypatch.setattr(httpx, "AsyncClient", fake)


async def test_commands_and_answers_are_logged_a_poll_only_when_it_changes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    down = httpx.ConnectError("no route")
    _board(monkeypatch, ["0000", "0000", "0100", "0100", down, down])
    relay = Esp32HttpRelay("10.42.0.37", 80, "rahasia")
    await relay.status()
    await relay.status()  # same answer: not logged again
    await relay.pulse(2, 500)
    await relay.status()
    for _ in range(2):  # offline: logged once
        assert await relay.status() is None

    rows = [(e.direction, e.text, e.answer, e.ok) for e in reversed(relay.traffic.entries())]
    assert rows == [
        ("out", "(status)", "0000", True),
        ("out", "pulse 2 500", "0100", True),
        ("out", "(status)", "ConnectError: no route", False),
    ]
    assert "rahasia" not in str(rows)


def test_the_log_keeps_the_last_entries_and_cuts_long_text() -> None:
    traffic = Traffic()
    for i in range(MAX_ENTRIES + 5):
        traffic.sent(f"pulse {i}", "x" * (MAX_TEXT + 10), ok=True)
    entries = traffic.entries()
    assert len(entries) == MAX_ENTRIES and entries[0].text == f"pulse {MAX_ENTRIES + 4}"
    assert entries[0].answer is not None and entries[0].answer.endswith("...")


async def _send(port: int, raw: bytes) -> bytes:
    r, w = await asyncio.open_connection("127.0.0.1", port)
    w.write(raw)
    await w.drain()
    data = await r.read(200)
    w.close()
    return data


def _port(inbox: Esp32Inbox) -> int:
    assert inbox._server is not None
    port: int = inbox._server.sockets[0].getsockname()[1]
    return port


async def test_the_inbox_records_what_the_board_sends_raw() -> None:
    traffic, inbox = Traffic(), Esp32Inbox("127.0.0.1", 0)
    await inbox.start(traffic, "rahasia")
    port = _port(inbox)
    body = b"loop=1"
    req = b"POST /event HTTP/1.1\r\nX-Key: rahasia\r\nContent-Length: 6\r\n\r\n" + body
    assert (await _send(port, req)).endswith(b"OK\n")
    await _send(port, b"GET /hi?x=1 HTTP/1.1\r\nX-Key: salah\r\n\r\n")
    await _send(port, b"junk\r\n\r\n")
    await inbox.stop()

    rows = [(e.direction, e.text, e.ok, e.source) for e in reversed(traffic.entries())]
    assert rows == [
        ("in", "POST /event loop=1", True, "127.0.0.1"),
        ("in", "GET /hi?x=1", False, "127.0.0.1"),  # wrong key: shown, marked
        ("in", "(tidak terbaca: ValueError)", False, "127.0.0.1"),
    ]
    assert inbox.state().active is False
    with pytest.raises(OSError):
        await _send(port, b"GET / HTTP/1.1\r\n\r\n")


async def test_the_inbox_switches_itself_off() -> None:
    inbox = Esp32Inbox("127.0.0.1", 0)
    await inbox.start(Traffic(), None, minutes=0.05 / 60)
    await asyncio.sleep(0.3)
    assert inbox.state().active is False


async def _client(io: dict[str, object], inbox: Esp32Inbox) -> AsyncIterator[httpx.AsyncClient]:
    app = FastAPI()
    app.state.services = SimpleNamespace(io=io, esp32_inbox=inbox)
    app.include_router(esp32_traffic.router, prefix="/api/v1")
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://e") as c:
        yield c


async def test_api_lists_the_traffic_and_switches_the_inbox() -> None:
    relay = Esp32HttpRelay("10.42.0.37", 80)
    relay.traffic.sent("pulse 3 500", "0010", ok=True)
    inbox = Esp32Inbox("127.0.0.1", 0)
    async for http in _client({"relay-wifi": relay}, inbox):
        got = (await http.get("/api/v1/io/esp32-traffic")).json()
        assert got["available"] and not got["inbox_active"]
        assert got["entries"][0]["text"] == "pulse 3 500"
        on = (await http.post("/api/v1/io/esp32-traffic/inbox", json={"on": True})).json()
        assert on["inbox_active"] and on["inbox_until"]
        off = (await http.post("/api/v1/io/esp32-traffic/inbox", json={"on": False})).json()
        assert not off["inbox_active"]
    async for http in _client({}, Esp32Inbox("127.0.0.1", 0)):
        assert (await http.get("/api/v1/io/esp32-traffic")).json()["available"] is False
        r = await http.post("/api/v1/io/esp32-traffic/inbox", json={"on": True})
        assert r.status_code == 409 and r.json()["detail"]["reason"] == "NO_ESP32"

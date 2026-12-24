"""The developer's bridge to the ESP32 (devices/esp32_bridge.py) and its API on the Palang tab."""

import asyncio
import uuid
from collections.abc import AsyncIterator
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest
from fastapi import FastAPI

from spbe_edge.api import barrier
from spbe_edge.config import Settings, load_config
from spbe_edge.devices.esp32_bridge import Esp32Bridge

CFG = load_config(Path(__file__).parents[1] / "config.example.yaml")


async def _echo_server() -> tuple[asyncio.Server, int]:
    async def echo(r: asyncio.StreamReader, w: asyncio.StreamWriter) -> None:
        w.write(b"esp:" + await r.read(100))
        await w.drain()
        w.close()

    server = await asyncio.start_server(echo, "127.0.0.1", 0)
    return server, server.sockets[0].getsockname()[1]


def _port(bridge: Esp32Bridge) -> int:
    assert bridge._server is not None
    port: int = bridge._server.sockets[0].getsockname()[1]
    return port


async def _ask(port: int) -> bytes:
    r, w = await asyncio.open_connection("127.0.0.1", port)
    w.write(b"hi")
    await w.drain()
    data = await r.read(100)
    w.close()
    return data


async def test_passes_a_connection_through_and_closes() -> None:
    target, tport = await _echo_server()
    bridge = Esp32Bridge("127.0.0.1", 0)
    assert bridge.state().active is False
    await bridge.start("127.0.0.1", tport)
    port = _port(bridge)
    assert bridge.state().active and bridge.state().until is not None
    assert await _ask(port) == b"esp:hi"
    await bridge.stop()
    assert bridge.state().active is False and bridge.state().until is None
    with pytest.raises(OSError):
        await _ask(port)
    await bridge.stop()  # a second stop is harmless
    target.close()


async def test_switches_itself_off() -> None:
    target, tport = await _echo_server()
    bridge = Esp32Bridge("127.0.0.1", 0)
    await bridge.start("127.0.0.1", tport, minutes=0.05 / 60)
    await asyncio.sleep(0.3)
    assert bridge.state().active is False
    target.close()


async def test_a_second_start_renews_and_a_dead_esp32_closes_the_client() -> None:
    bridge = Esp32Bridge("127.0.0.1", 0)
    await bridge.start("127.0.0.1", 1)  # nothing listens on port 1
    first = bridge.state().until
    await bridge.start("127.0.0.1", 1)
    assert bridge.state().active and bridge.state().until != first
    assert await _ask(_port(bridge)) == b""  # refused upstream: the client is closed, no crash
    await bridge.stop()


ESP32 = CFG.model_copy(
    update={
        "devices": CFG.devices.model_copy(
            update={
                "io_modules": [
                    *CFG.devices.io_modules,
                    CFG.devices.io_modules[0].model_copy(
                        update={"id": "relay-wifi", "driver": "esp32_http", "host": "127.0.0.1"}
                    ),
                ]
            }
        )
    }
)


async def client(cfg: Settings, bridge: Esp32Bridge) -> AsyncIterator[httpx.AsyncClient]:
    app = FastAPI()
    app.state.services = SimpleNamespace(cfg=cfg, io={}, esp32_bridge=bridge)
    app.include_router(barrier.router, prefix="/api/v1")
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://e") as c:
        yield c


async def test_api_opens_and_closes_the_bridge() -> None:
    target, tport = await _echo_server()
    cfg = ESP32.model_copy(
        update={
            "devices": ESP32.devices.model_copy(
                update={
                    "io_modules": [
                        *ESP32.devices.io_modules[:-1],
                        ESP32.devices.io_modules[-1].model_copy(update={"port": tport}),
                    ]
                }
            )
        }
    )
    bridge = Esp32Bridge("127.0.0.1", 0)
    headers = {"x-staff-id": str(uuid.uuid4())}
    async for http in client(cfg, bridge):
        got = (await http.get("/api/v1/io/esp32-access")).json()
        assert got["available"] is True and got["active"] is False
        assert got["target"] == f"127.0.0.1:{tport}"
        got = (
            await http.post("/api/v1/io/esp32-access", json={"on": True}, headers=headers)
        ).json()
        assert got["active"] is True and got["until"] and got["url"] == "http://127.0.0.1:0/"
        assert await _ask(_port(bridge)) == b"esp:hi"
        got = (await http.post("/api/v1/io/esp32-access", json={"on": False})).json()
        assert got["active"] is False
        assert (await http.post("/api/v1/io/esp32-access", json={})).status_code == 422
    target.close()


async def test_api_refuses_without_an_esp32_or_a_hotspot() -> None:
    async for http in client(CFG, Esp32Bridge("127.0.0.1", 0)):
        assert (await http.get("/api/v1/io/esp32-access")).json()["available"] is False
        r = await http.post("/api/v1/io/esp32-access", json={"on": True})
        assert r.status_code == 409 and r.json()["detail"]["reason"] == "NO_ESP32"
    async for http in client(ESP32, Esp32Bridge("192.0.2.1", 8037)):  # an address this host lacks
        r = await http.post("/api/v1/io/esp32-access", json={"on": True})
        assert r.status_code == 502 and r.json()["detail"]["reason"] == "ESP32_ACCESS_FAILED"

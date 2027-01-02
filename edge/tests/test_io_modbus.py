"""The Modbus TCP IO module against a fake device on a real socket (127.0.0.1): the barrier pulse,
the loop read, a Modbus exception, a timeout, a reconnect after the device dropped; then a lane on
that device at runtime: the loop brings the truck, the lane's decision opens the barrier there,
a close is refused while the truck is on the loop, the clear loop ends the visit."""

import asyncio
import struct
from collections.abc import AsyncIterator, Callable
from pathlib import Path

import httpx
import pytest
import yaml
from helpers import ListSource, Scripted
from test_api_lanes import BASE, CFG, SCRIPT, TRUCK_TAG, Gate, SeedClock, Sessions

from spbe_edge.api import lanes as lanes_api
from spbe_edge.api.app import create_app
from spbe_edge.api.deps import Services
from spbe_edge.config import Settings
from spbe_edge.db import models as m
from spbe_edge.devices import io_check, io_modbus
from spbe_edge.devices.camera import CameraRegistry
from spbe_edge.devices.io_modbus import ModbusError, ModbusTcpIoModule
from spbe_edge.topics import ALERT, BARRIER_CMD, BarrierCmd

INPUTS = 8  # a small module, inputs 0..7


class FakeDevice:
    """A Modbus TCP server: coils and discrete inputs in memory, every coil write logged."""

    def __init__(self) -> None:
        self.coils: dict[int, bool] = {}
        self.inputs: dict[int, bool] = {}
        self.writes: list[tuple[int, bool]] = []
        self.silent = False  # take requests, answer none
        self.port = 0
        self._server: asyncio.Server | None = None
        self._clients: list[asyncio.StreamWriter] = []

    async def start(self) -> None:
        self._server = await asyncio.start_server(self._serve, "127.0.0.1", self.port)
        self.port = self._server.sockets[0].getsockname()[1]

    async def stop(self) -> None:
        """The device off the network: its connections dropped, nothing listening."""
        assert self._server is not None
        self._server.close()
        for w in self._clients:
            w.close()
        self._clients.clear()
        await self._server.wait_closed()

    async def _serve(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        self._clients.append(writer)
        try:
            while True:
                tid, _proto, length, unit = struct.unpack(">HHHB", await reader.readexactly(7))
                pdu = await reader.readexactly(length - 1)
                if self.silent:
                    continue
                answer = self._answer(pdu)
                writer.write(struct.pack(">HHHB", tid, 0, len(answer) + 1, unit) + answer)
                await writer.drain()
        except (asyncio.IncompleteReadError, ConnectionError):
            pass

    def _answer(self, pdu: bytes) -> bytes:
        fc, addr, value = struct.unpack(">BHH", pdu)
        if fc == 0x05:
            self.coils[addr] = value == 0xFF00
            self.writes.append((addr, self.coils[addr]))
            return pdu
        if fc == 0x02 and addr + value <= INPUTS:
            bits = sum(1 << i for i in range(value) if self.inputs.get(addr + i, False))
            return bytes([0x02, 1, bits])
        return bytes([fc | 0x80, 0x02])  # illegal data address


@pytest.fixture
async def device() -> AsyncIterator[FakeDevice]:
    d = FakeDevice()
    await d.start()
    yield d
    await d.stop()


@pytest.fixture(autouse=True)
def quick_backoff(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(io_modbus, "BACKOFF_S", (0.05,))


def module_on(d: FakeDevice, timeout_s: float = 1.0) -> ModbusTcpIoModule:
    return ModbusTcpIoModule("127.0.0.1", d.port, unit=1, timeout_s=timeout_s)


async def test_pulse_turns_the_relay_on_then_off(device: FakeDevice) -> None:
    mod = module_on(device)
    await mod.pulse(3, 50)
    mod.close()

    assert device.writes == [(3, True), (3, False)]
    assert mod.ok


async def test_read_input_reads_the_loop(device: FakeDevice) -> None:
    mod = module_on(device)
    device.inputs[2] = True
    occupied, clear = await mod.read_input(2), await mod.read_input(1)
    mod.close()

    assert (occupied, clear) == (True, False)


async def test_a_modbus_exception_is_an_error_and_keeps_the_connection(device: FakeDevice) -> None:
    mod = module_on(device)
    with pytest.raises(ModbusError, match="exception code 2"):
        await mod.read_input(99)
    still = await mod.read_input(0)
    mod.close()

    assert still is False
    assert mod.ok  # the device answered: it is reachable


async def test_a_silent_device_times_out(device: FakeDevice) -> None:
    mod = module_on(device, timeout_s=0.2)
    device.silent = True
    with pytest.raises(TimeoutError):
        await mod.read_input(0)
    mod.close()

    assert not mod.ok


async def test_it_reconnects_once_the_device_is_back(
    device: FakeDevice, caplog: pytest.LogCaptureFixture
) -> None:
    mod = module_on(device, timeout_s=0.5)
    assert await mod.read_input(0) is False
    await device.stop()
    with pytest.raises((OSError, asyncio.IncompleteReadError)):
        await mod.read_input(0)
    with pytest.raises(ConnectionError, match="waiting"):
        await mod.read_input(0)  # within the backoff: no new connection tried
    down = mod.ok
    await device.start()  # same port
    await asyncio.sleep(0.1)
    device.inputs[0] = True
    back = await mod.read_input(0)
    mod.close()

    assert (down, back, mod.ok) == (False, True, True)
    assert caplog.text.count("unreachable") == 1  # one warning per outage


async def test_a_barrier_command_does_not_wait_for_the_backoff(device: FakeDevice) -> None:
    mod = module_on(device, timeout_s=0.5)
    await device.stop()
    with pytest.raises((OSError, asyncio.IncompleteReadError)):
        await mod.read_input(0)
    await device.start()
    await mod.set_coil(0, True)  # at once, though the poller would still wait
    mod.close()

    assert device.writes == [(0, True)]


# --- a lane on the device, at runtime ------------------------------------------------------------


def modbus_cfg(port: int) -> Settings:
    """The test config with io-1 a modbus_tcp module on the fake device."""
    io = [m.model_copy(update={"host": "127.0.0.1", "port": port}) for m in BASE.devices.io_modules]
    timeouts = CFG.timeouts.model_copy(update={"passing_min_s": 0.5})  # real seconds: a short pass
    devices = CFG.devices.model_copy(update={"io_modules": io})
    return CFG.model_copy(update={"devices": devices, "timeouts": timeouts})


async def test_the_technicians_check_pulses_a_barrier_and_reads_the_loops(
    device: FakeDevice, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    config = tmp_path / "config.yaml"
    config.write_text(yaml.safe_dump(modbus_cfg(device.port).model_dump(mode="json")))
    device.inputs[1] = True  # a truck on OUT-1's loop

    ok = await io_check.check(str(config), "IN-1", watch=False)
    unknown = await io_check.check(str(config), "IN-9", watch=False)
    await device.stop()
    down = await io_check.check(str(config), None, watch=False)
    await device.start()

    out = capsys.readouterr().out
    assert (ok, unknown, down) == (0, 1, 1)
    assert device.writes == [(0, True), (0, False)]
    assert "IN-1: loop input 0 kosong" in out and "OUT-1: loop input 1 ADA kendaraan" in out
    assert "GAGAL dibaca" in out


async def until(check: Callable[[], bool], wait_s: float = 5.0) -> None:
    for _ in range(int(wait_s / 0.05)):
        if check():
            return
        await asyncio.sleep(0.05)
    raise AssertionError("timed out")


async def test_the_lane_opens_the_barrier_on_the_device_and_never_closes_onto_the_truck(
    db: Sessions, face_key: bytes, device: FakeDevice
) -> None:
    async with db() as s, s.begin():
        s.add_all(m.GateSetting(key=k, enabled=True) for k in m.GATE_SWITCHES)
    camera = ListSource([])
    svc = Services(
        cfg=modbus_cfg(device.port),
        sessions=db,
        face=Scripted(SCRIPT).engine(),
        cameras=CameraRegistry(lambda _cfg: camera),
        face_key=face_key,
        clock=SeedClock(),
    )
    lanes_api.start_lanes(svc)
    transport = httpx.ASGITransport(app=create_app(svc))
    try:
        async with httpx.AsyncClient(transport=transport, base_url="http://edge") as http:
            gate = Gate(http, camera, db)
            in_lane = BASE.lanes[0].io
            device.inputs[in_lane.loop_input] = True  # the truck drives onto IN-1's loop
            arrived = await gate.until("IDENTIFYING")
            await gate.post("rfid", {"epc": TRUCK_TAG})
            await gate.post("plate", {"plate": "D 8123 ABC"})
            await gate.paper(TRUCK_TAG)
            await gate.until("CHECKLIST")
            passing = await gate.post(
                "checklist", {"apd_ok": True, "qty_ok": True, "notes": "sopir belum rekam wajah"}
            )
            (coil,) = in_lane.barrier_coils
            await until(lambda: device.writes == [(coil, True), (coil, False)])
            health = (await http.get("/api/v1/health")).json()

            with svc.bus.subscribe("IN-1", ALERT) as alerts:
                svc.bus.publish("IN-1", BARRIER_CMD, BarrierCmd(action="close", reason="test"))
                await until(lambda: not alerts.empty())
                blocked = alerts.get_nowait().code
            device.inputs[in_lane.loop_input] = False  # the truck passed
            idle = await gate.until("IDLE")
            await until(lambda: len(device.writes) == 3)  # the pass's close, the loop now clear
    finally:
        await lanes_api.stop_lanes(svc)

    assert arrived["state"] == "IDENTIFYING"
    assert (passing["state"], passing["barrier"]) == ("PASSING", "open")
    assert blocked == "BARRIER_CLOSE_BLOCKED"
    # no close written onto the truck; the one after it passed: set_coil off, no lowering relay
    assert device.writes == [(coil, True), (coil, False), (coil, False)]
    assert (idle["state"], idle["barrier"]) == ("IDLE", "closed")
    assert health["io"] == {"io-1": True}
    assert svc.io == {}  # closed at stop

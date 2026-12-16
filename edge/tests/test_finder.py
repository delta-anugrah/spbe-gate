"""The device finder (SPEC-EDGE §3.6): a device whose IP changed is found again by its MAC, only
by that MAC, at most one sweep a minute and only after the device has been away 30 s."""

import asyncio
import json
from datetime import UTC, datetime
from ipaddress import IPv4Interface
from pathlib import Path

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from spbe_edge.bus import Bus
from spbe_edge.clock import Clock, FakeClock
from spbe_edge.config import CameraConfig
from spbe_edge.db import models as m
from spbe_edge.db.repo import ReaderSetup
from spbe_edge.devices import finder as finder_mod
from spbe_edge.devices.anpr_cameras import AnprCameras
from spbe_edge.devices.base import RfidReader
from spbe_edge.devices.camera import CameraRegistry, CaptureSource
from spbe_edge.devices.finder import Finder, follow_once, parse_arp, parse_ip_addr, sweep_networks
from spbe_edge.devices.io_modbus import ModbusTcpIoModule
from spbe_edge.devices.rfid_readers import RfidReaders
from spbe_edge.devices.rfid_uhf import Streams, UhfTcpReader

T0 = datetime(2026, 12, 16, 3, 0, tzinfo=UTC)
MAC_A, MAC_B = "aa:bb:cc:00:00:01", "aa:bb:cc:00:00:02"
OLD, NEW = "10.43.0.11", "10.43.0.57"
Sessions = async_sessionmaker[AsyncSession]

ARP_TEXT = """IP address       HW type     Flags       HW address            Mask     Device
10.43.0.11       0x1         0x2         AA:BB:CC:00:00:01     *        enp1s0
10.43.0.12       0x1         0x0         00:00:00:00:00:00     *        enp1s0
10.43.0.13       0x1         0x6         aa:bb:cc:00:00:02     *        enp1s0
garbage
"""


class FakeNet:
    """The neighbour table and the sweeps, by hand."""

    def __init__(self, table: dict[str, str]) -> None:
        self.table, self.sweeps = table, 0
        self.after_read: dict[str, str] | None = (
            None  # the table once read once more (ARP settling)
        )

    def arp(self) -> dict[str, str]:
        read = dict(self.table)
        if self.after_read is not None:
            self.table, self.after_read = self.after_read, None
        return read

    async def addresses(self) -> list[IPv4Interface]:
        return [IPv4Interface("10.43.0.2/24")]

    async def sweep(self, _addrs: list[IPv4Interface]) -> None:
        self.sweeps += 1


def _finder(net: FakeNet, clock: FakeClock, state: Path | None = None) -> Finder:
    return Finder(state, clock, arp=net.arp, addresses=net.addresses, sweeper=net.sweep)


def test_arp_keeps_only_complete_entries() -> None:
    assert parse_arp(ARP_TEXT) == {OLD: MAC_A, "10.43.0.13": MAC_B}


def test_networks_to_sweep() -> None:
    raw = json.dumps(
        [
            {"ifname": "lo", "link_type": "loopback",
             "addr_info": [{"family": "inet", "local": "127.0.0.1", "prefixlen": 8}]},
            {"ifname": "enp1s0", "link_type": "ether",
             "addr_info": [{"family": "inet", "local": "10.43.0.2", "prefixlen": 24}]},
            {"ifname": "wlp2s0", "link_type": "ether",
             "addr_info": [{"family": "inet", "local": "192.168.4.9", "prefixlen": 22}]},
            {"ifname": "enp3s0", "link_type": "ether",
             "addr_info": [{"family": "inet", "local": "172.16.9.30", "prefixlen": 16}]},
            {"ifname": "wlp4s0", "link_type": "ether",
             "addr_info": [{"family": "inet", "local": "10.42.0.1", "prefixlen": 24}]},
            {"ifname": "wg0", "link_type": "none",
             "addr_info": [{"family": "inet", "local": "100.64.0.5", "prefixlen": 10}]},
        ]
    )  # fmt: skip
    addrs = parse_ip_addr(raw)

    assert [str(n) for n in sweep_networks(addrs)] == [
        "10.43.0.0/24", "192.168.4.0/22", "172.16.9.0/24",
    ]  # fmt: skip
    assert sweep_networks([IPv4Interface("127.0.0.1/8")]) == []


def test_parses_real_ip_addr_output() -> None:
    # Ubuntu 24.04's `ip -j addr show`, trimmed (a PC SPBE VM, 2026-12-16); `-4` drops link_type
    raw = (
        '[{"ifindex":1,"ifname":"lo","flags":["LOOPBACK","UP"],"link_type":"loopback","address":"00:00:00:00:00:00",'
        '"addr_info":[{"family":"inet","local":"127.0.0.1","prefixlen":8},{"family":"inet6","local":"::1","prefixlen":128}]},'
        '{"ifindex":2,"ifname":"enp0s1","flags":["UP"],"link_type":"ether","address":"52:54:00:69:d7:b1",'
        '"addr_info":[{"family":"inet","local":"10.43.0.1","prefixlen":24},'
        '{"family":"inet","local":"192.168.252.17","prefixlen":24,"dynamic":true},'
        '{"family":"inet6","local":"fe80::5054:ff:fe69:d7b1","prefixlen":64}]},'
        '{"ifindex":3,"ifname":"hwsim0","flags":["UP"],"link_type":"ieee802.11/radiotap","addr_info":[]},'
        '{"ifindex":4,"ifname":"wlan0","flags":["UP"],"link_type":"ether","address":"02:00:00:00:00:00",'
        '"addr_info":[{"family":"inet","local":"10.42.0.1","prefixlen":24}]}]'
    )

    assert [str(a) for a in parse_ip_addr(raw)] == [
        "10.43.0.1/24",
        "192.168.252.17/24",
        "10.42.0.1/24",
    ]


async def test_relocate_rechecks_when_an_old_address_is_still_cached(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(finder_mod, "RECHECK_S", 0)
    net, clock = FakeNet({OLD: MAC_A}), FakeClock(T0)
    finder = _finder(net, clock)
    finder.learn("rfid:R1", OLD)
    assert await finder.relocate("rfid:R1", OLD) is None  # starts the 30 s
    await clock.advance(31)
    # right after the sweep the address it had moments ago (.30) is still cached; then only .40
    net.table = {OLD: MAC_A, "10.43.0.30": MAC_A, "10.43.0.40": MAC_A}
    net.after_read = {OLD: MAC_A, "10.43.0.40": MAC_A}

    assert await finder.relocate("rfid:R1", OLD) == "10.43.0.40"


async def test_relocate_refuses_to_guess_between_two_addresses(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(finder_mod, "RECHECK_S", 0)
    net, clock = FakeNet({OLD: MAC_A}), FakeClock(T0)
    finder = _finder(net, clock)
    finder.learn("rfid:R1", OLD)
    assert await finder.relocate("rfid:R1", OLD) is None  # starts the 30 s
    await clock.advance(31)
    net.table = {"10.43.0.30": MAC_A, "10.43.0.40": MAC_A}

    assert await finder.relocate("rfid:R1", OLD) is None


async def test_relocate_waits_30_s_then_finds_only_the_learned_mac() -> None:
    net, clock = FakeNet({OLD: MAC_A, NEW: MAC_B}), FakeClock(T0)
    finder = _finder(net, clock)
    finder.learn("rfid:R1", OLD)

    assert await finder.relocate("rfid:R1", OLD) is None  # down for 0 s: no sweep yet
    await clock.advance(31)
    assert await finder.relocate("rfid:R1", OLD) is None  # another MAC at NEW: never taken
    assert net.sweeps == 1

    net.table[NEW] = MAC_A
    assert await finder.relocate("rfid:R1", OLD) == NEW  # found without a new sweep (rate limit)
    assert net.sweeps == 1


async def test_a_device_is_never_followed_onto_the_tablet_hotspot() -> None:
    net, clock = FakeNet({OLD: MAC_A}), FakeClock(T0)
    finder = _finder(net, clock)
    finder.learn("rfid:R1", OLD)
    await finder.relocate("rfid:R1", OLD)
    await clock.advance(31)

    net.table = {"10.42.0.150": MAC_A}  # a tablet spoofing the reader's MAC
    assert await finder.relocate("rfid:R1", OLD) is None


async def test_an_unknown_mac_never_sweeps() -> None:
    net, clock = FakeNet({NEW: MAC_A}), FakeClock(T0)
    finder = _finder(net, clock)
    await finder.relocate("rfid:R1", OLD)
    await clock.advance(120)

    assert await finder.relocate("rfid:R1", OLD) is None and net.sweeps == 0


async def test_one_sweep_a_minute_for_all_devices() -> None:
    net, clock = FakeNet({OLD: MAC_A, "10.43.0.12": MAC_B}), FakeClock(T0)
    finder = _finder(net, clock)
    finder.learn("rfid:R1", OLD)
    finder.learn("io:io-1", "10.43.0.12")
    await finder.relocate("rfid:R1", OLD)
    await finder.relocate("io:io-1", "10.43.0.12")
    await clock.advance(31)

    await finder.relocate("rfid:R1", OLD)
    await finder.relocate("io:io-1", "10.43.0.12")
    await clock.advance(30)
    await finder.relocate("rfid:R1", OLD)
    assert net.sweeps == 1
    await clock.advance(30)
    await finder.relocate("rfid:R1", OLD)
    assert net.sweeps == 2


async def test_learn_resets_the_down_time() -> None:
    net, clock = FakeNet({OLD: MAC_A}), FakeClock(T0)
    finder = _finder(net, clock)
    finder.learn("rfid:R1", OLD)
    await finder.relocate("rfid:R1", OLD)
    await clock.advance(20)
    finder.learn("rfid:R1", OLD)  # answered again
    await clock.advance(20)

    assert await finder.relocate("rfid:R1", OLD) is None and net.sweeps == 0


async def test_the_state_file_keeps_macs_and_moves(tmp_path: Path) -> None:
    state = tmp_path / "data" / "device-finder.json"
    net, clock = FakeNet({OLD: MAC_A}), FakeClock(T0)
    finder = _finder(net, clock, state)
    finder.learn("io:io-1", OLD)
    await finder.relocate("io:io-1", OLD)
    await clock.advance(31)
    net.table = {NEW: MAC_A}
    assert await finder.relocate("io:io-1", OLD) == NEW

    again = _finder(FakeNet({}), FakeClock(T0), state)

    assert again.host_for("io:io-1", OLD) == NEW
    assert again.host_for("io:io-1", "10.43.0.99") == "10.43.0.99"  # config.yaml was edited
    state.write_text("{not json", encoding="utf-8")
    assert _finder(FakeNet({}), FakeClock(T0), state).host_for("io:io-1", OLD) == OLD


async def test_a_lost_io_module_gets_its_new_host() -> None:
    net, clock = FakeNet({OLD: MAC_A}), FakeClock(T0)
    finder = _finder(net, clock)
    module = ModbusTcpIoModule(OLD, 502, 1)
    module.ok = True
    await follow_once(finder, {"io-1": module}, "io")
    module.ok = False
    await follow_once(finder, {"io-1": module}, "io")
    await clock.advance(31)
    net.table = {NEW: MAC_A}
    await follow_once(finder, {"io-1": module}, "io")

    assert module.host == NEW and finder.host_for("io:io-1", OLD) == NEW


async def _never(_host: str, _port: int) -> Streams:
    await asyncio.get_running_loop().create_future()  # no real network: waits until cancelled
    raise AssertionError


def _offline_uhf(setup: ReaderSetup, clock: Clock) -> RfidReader:
    return UhfTcpReader(setup.host, setup.port, clock, opener=_never)


async def test_a_lost_rfid_reader_gets_its_new_host_on_its_row(db: Sessions) -> None:
    async with db() as s:
        s.add(m.RfidReader(code="RFID-001", name="Gate", driver="uhf_tcp", host=OLD, port=6000))
        await s.commit()
    net, clock = FakeNet({OLD: MAC_A}), FakeClock(T0)
    readers = RfidReaders(db, Bus(), clock, opener=_offline_uhf, finder=_finder(net, clock))
    await readers.reload()
    reader = readers._running["RFID-001"].reader
    assert isinstance(reader, UhfTcpReader)
    reader.connected = True
    await readers.reload()  # learns the MAC
    reader.connected = False
    await readers.reload()
    await clock.advance(31)
    net.table = {NEW: MAC_A}
    await readers.reload()  # moves the row
    await readers.reload()  # restarts the reader there

    async with db() as s:
        host = await s.scalar(select(m.RfidReader.host).where(m.RfidReader.code == "RFID-001"))
    moved = readers._running["RFID-001"].reader
    assert host == NEW and isinstance(moved, UhfTcpReader) and moved.host == NEW
    await readers.stop()


def _rtsp(host: str) -> CameraConfig:
    return CameraConfig(url=f"rtsp://admin@{host}:554/Streaming/Channels/101", driver="rtsp")


class _DeadCapture:
    def isOpened(self) -> bool:  # noqa: N802
        return False

    def read(self) -> tuple[bool, None]:
        return False, None

    def get(self, _prop: int) -> float:
        return 0.0

    def release(self) -> None:
        pass


async def test_a_lost_anpr_camera_gets_its_new_host_on_its_row(
    db: Sessions, face_key: bytes
) -> None:
    async with db() as s:
        lane = await s.scalar(select(m.Lane.id).where(m.Lane.code == "IN-1"))
        assert lane is not None
        s.add(m.AnprCamera(code="ANPR-001", name="Plat", lane_id=lane, host=OLD, username="admin"))
        await s.commit()
    net, clock = FakeNet({OLD: MAC_A}), FakeClock(T0)
    finder = _finder(net, clock)
    finder.learn("anpr:ANPR-001", OLD)  # as a live stream would have
    registry = CameraRegistry(lambda cfg: CaptureSource(cfg.url, opener=lambda _s: _DeadCapture()))
    cams = AnprCameras(db, face_key, registry, finder)
    try:
        await cams.reload()
        registry.get(_rtsp(OLD))
        await cams.reload()  # an open stream with no frame: down from now
        await clock.advance(31)
        net.table = {NEW: MAC_A}
        await cams.reload()
        async with db() as s:
            host = await s.scalar(select(m.AnprCamera.host))
        await cams.reload()

        assert host == NEW
        assert registry.peek(_rtsp(OLD)) is None  # the old stream was closed
        assert cams.status()[0].code == "ANPR-001" and registry.peek(_rtsp(NEW)) is not None
    finally:
        registry.stop()

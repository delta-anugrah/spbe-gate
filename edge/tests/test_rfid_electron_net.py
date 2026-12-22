"""The Electron reader's network module over UDP, against a fake module on a local socket."""

import asyncio
from typing import cast

import pytest

from spbe_edge.devices.rfid_electron_net import NetError, mac_of, read_network, set_network

STORED = {"IP": "192.168.1.190", "NM": "255.255.255.0", "GI": "192.168.1.1", "PN": "6000"}
STORED |= {"DH": "0", "FE": "0.2.3.4.120.240"}


class FakeModule(asyncio.DatagramProtocol):
    """Answers as the vendor's pages say: G and S only after L."""

    def __init__(self, refuse: str = "") -> None:
        self.got: list[str] = []
        self.logged_in = False
        self.refuse = refuse  # a command answered F
        self.transport: asyncio.DatagramTransport | None = None

    def connection_made(self, transport: asyncio.BaseTransport) -> None:
        self.transport = cast(asyncio.DatagramTransport, transport)  # not a subclass on 3.11

    def datagram_received(self, data: bytes, addr: tuple[str | int, ...]) -> None:
        command = data.decode()
        self.got.append(command)
        if command in ("E", "O"):
            return
        assert self.transport is not None
        self.transport.sendto(self.answer(command).encode(), addr)

    def answer(self, command: str) -> str:
        if command == "L":
            self.logged_in = True
            return "A"
        if not self.logged_in:
            return "D"
        if command == self.refuse:
            return "F"
        if command[0] == "G":
            return "A" + STORED[command[1:]]
        return "A"


async def module(fake: FakeModule) -> tuple[asyncio.DatagramTransport, int]:
    loop = asyncio.get_running_loop()
    transport, _ = await loop.create_datagram_endpoint(lambda: fake, local_addr=("127.0.0.1", 0))
    return transport, transport.get_extra_info("sockname")[1]


async def test_read_network_logs_in_and_reads_each_setting() -> None:
    fake = FakeModule()
    transport, port = await module(fake)

    info = await read_network("127.0.0.1", 1.0, port)

    assert info.ip == "192.168.1.190" and info.netmask == "255.255.255.0"
    assert (info.gateway, info.port, info.dhcp) == ("192.168.1.1", 6000, False)
    assert info.mac == "00:02:03:04:78:f0"
    await asyncio.sleep(0.05)  # the last datagram (O, no answer) still in flight
    assert fake.got == ["L", "GIP", "GNM", "GGI", "GPN", "GDH", "GFE", "O"]
    transport.close()


async def test_set_network_sends_the_settings_then_reboots() -> None:
    fake = FakeModule()
    transport, port = await module(fake)

    await set_network("127.0.0.1", "10.43.0.50", "255.255.255.0", "10.43.0.1", 6000, 1.0, port)

    await asyncio.sleep(0.05)  # the last datagram (E, no answer) still in flight
    assert fake.got == [
        "L",
        "SIP10.43.0.50",
        "SNM255.255.255.0",
        "SGI10.43.0.1",
        "SPN6000",
        "SDH0",
        "E",
    ]
    transport.close()


async def test_a_refused_setting_stops_before_the_reboot() -> None:
    fake = FakeModule(refuse="SGI10.43.0.1")
    transport, port = await module(fake)

    with pytest.raises(NetError, match="failed"):
        await set_network("127.0.0.1", "10.43.0.50", "255.255.255.0", "10.43.0.1", 6000, 1.0, port)

    assert "E" not in fake.got and "SPN6000" not in fake.got
    transport.close()


@pytest.mark.parametrize(
    ("ip", "mask", "gateway", "port"),
    [
        ("10.43.0.300", "255.255.255.0", "10.43.0.1", 6000),
        ("10.43.0.50", "255.0.255.0", "10.43.0.1", 6000),
        ("10.43.0.50", "255.255.255.0", "10.44.0.1", 6000),
        ("10.43.0.255", "255.255.255.0", "10.43.0.1", 6000),
        ("10.43.0.50", "255.255.255.0", "10.43.0.1", 23),
        ("10.43.0.50", "255.255.255.0", "10.43.0.1", 65535),
    ],
)
async def test_a_bad_address_is_refused_before_anything_is_sent(
    ip: str, mask: str, gateway: str, port: int
) -> None:
    fake = FakeModule()
    transport, udp = await module(fake)

    with pytest.raises(ValueError):
        await set_network("127.0.0.1", ip, mask, gateway, port, 1.0, udp)

    assert fake.got == []
    transport.close()


class Silent(FakeModule):
    def datagram_received(self, data: bytes, addr: tuple[str | int, ...]) -> None:
        self.got.append(data.decode())


async def test_a_module_that_does_not_answer_times_out() -> None:
    silent = Silent()
    transport, port = await module(silent)

    with pytest.raises(TimeoutError):
        await read_network("127.0.0.1", 0.2, port)
    assert silent.got == ["L"]
    transport.close()


def test_a_mac_not_in_dot_decimal_is_kept() -> None:
    assert mac_of("00-02-03-04-78-F0") == "00-02-03-04-78-F0"

"""The Electron HW-VX6346KL's network module (the serial-to-ethernet bridge inside the box), set
over UDP port 65535 with text commands: L login, G<ss> get, S<ss><value> set, E reboot, O logout.
Each reply starts with A (done) or C/R/D/F (command error, refused, denied, failed). Syntax from
https://electron.id/protocol/hw-vx-ip-protocol/ and its example code; not tried on the real reader
yet (2026-12-22), so the reply shapes marked "unverified" are guesses from those pages."""

import asyncio
import ipaddress
from dataclasses import dataclass

PORT = 65535
ERRORS = {"C": "command error", "R": "refused", "D": "denied", "F": "failed"}


class NetError(Exception):
    """The network module did not answer A."""


@dataclass(frozen=True)
class NetworkInfo:
    ip: str
    netmask: str
    gateway: str
    port: int  # the TCP port of the RFID commands
    dhcp: bool
    mac: str  # aa:bb:cc:dd:ee:ff


class _Replies(asyncio.DatagramProtocol):
    def __init__(self) -> None:
        self.queue: asyncio.Queue[bytes] = asyncio.Queue()

    def datagram_received(self, data: bytes, addr: tuple[str | int, ...]) -> None:
        self.queue.put_nowait(data)


class _Session:
    def __init__(self, host: str, port: int, timeout: float) -> None:
        self._addr, self._timeout = (host, port), timeout
        self._transport: asyncio.DatagramTransport | None = None
        self._replies = _Replies()

    async def __aenter__(self) -> "_Session":
        loop = asyncio.get_running_loop()
        self._transport, _ = await loop.create_datagram_endpoint(
            lambda: self._replies, remote_addr=self._addr
        )
        return self

    async def __aexit__(self, *_: object) -> None:
        if self._transport is not None:
            self._transport.close()

    async def ask(self, command: str) -> str:
        """The value after A; NetError on any other reply, TimeoutError on none."""
        assert self._transport is not None
        self._transport.sendto(command.encode("ascii"))
        reply = (await asyncio.wait_for(self._replies.queue.get(), self._timeout)).decode("ascii")
        if not reply.startswith("A"):
            why = ERRORS.get(reply[:1], f"reply {reply[:1]!r}")
            raise NetError(f"{command[:3]}: {why}")
        return reply[1:].strip()  # unverified: whether a reply carries a CR/LF

    def send(self, command: str) -> None:
        assert self._transport is not None
        self._transport.sendto(command.encode("ascii"))


def mac_of(value: str) -> str:
    """The module gives a MAC in dot-decimal (0.2.3.4.120.240); unverified for GFE, as for X."""
    parts = value.split(".")
    if len(parts) == 6 and all(p.isdigit() and int(p) < 256 for p in parts):
        return ":".join(f"{int(p):02x}" for p in parts)
    return value


async def read_network(host: str, timeout_s: float = 3.0, port: int = PORT) -> NetworkInfo:
    """timeout_s: for each reply."""
    async with _Session(host, port, timeout_s) as s:
        await s.ask("L")
        values = [await s.ask(f"G{code}") for code in ("IP", "NM", "GI", "PN", "DH", "FE")]
        s.send("O")  # logout, so another host may log in; its answer does not matter
    ip, netmask, gateway, tcp_port, dhcp, mac = values
    return NetworkInfo(ip, netmask, gateway, int(tcp_port), dhcp == "1", mac_of(mac))


def _checked(ip: str, netmask: str, gateway: str, port: int) -> list[str]:
    """The S commands for a fixed address; ValueError on an address the module would take."""
    net = ipaddress.IPv4Network(f"{ipaddress.IPv4Address(ip)}/{netmask}", strict=False)
    addr, gw = ipaddress.IPv4Address(ip), ipaddress.IPv4Address(gateway)
    if addr in (net.network_address, net.broadcast_address) or gw not in net or gw == addr:
        raise ValueError("ip and gateway must be two hosts of one network")
    if not 1 <= port <= 65534 or port == 23:  # 23: refused by the module in TCP mode
        raise ValueError("port must be 1..65534, not 23")
    return [f"SIP{addr}", f"SNM{net.netmask}", f"SGI{gw}", f"SPN{port}", "SDH0"]


async def set_network(
    host: str,
    ip: str,
    netmask: str,
    gateway: str,
    port: int,
    timeout_s: float = 3.0,
    udp_port: int = PORT,
) -> None:
    """A fixed address (DHCP off: it would overwrite the netmask), then a reboot to apply it.
    A wrong address loses the reader from the network until someone resets it by hand.
    timeout_s: for each reply."""
    commands = _checked(ip, netmask, gateway, port)
    async with _Session(host, udp_port, timeout_s) as s:
        await s.ask("L")
        for command in commands:
            await s.ask(command)
        s.send("E")  # unverified: E's page lists only D as a reply, so none is awaited

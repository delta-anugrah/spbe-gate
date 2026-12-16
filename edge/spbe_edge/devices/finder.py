"""Finds a network device again by its MAC address when its IP changed (factory reset, DHCP, moved;
SPEC-EDGE §3.6). learn() remembers the MAC behind a host that just answered; relocate(), for a
device down at least DOWN, sweeps the PC's own networks so the kernel ARP-resolves every address,
then looks the learned MAC up in the neighbour table. Only the same MAC ever moves a device."""

import asyncio
import ipaddress
import json
import logging
import os
import re
import socket
import tempfile
from collections.abc import Awaitable, Callable, Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
from ipaddress import IPv4Address, IPv4Interface, IPv4Network
from pathlib import Path
from typing import Any, Protocol

from spbe_edge.clock import Clock, SystemClock

log = logging.getLogger(__name__)

ARP = Path("/proc/net/arp")
DOWN = timedelta(seconds=30)  # a device must be away this long before a sweep looks for it
SWEEP_EVERY = timedelta(seconds=60)  # at most one sweep per this, shared by every device
WIDEST = 22  # a network wider than this: only the /24 around the PC's own address is swept
BATCH, BATCH_GAP_S = 64, 0.1  # datagrams per burst: the kernel's neighbour table stays small
SETTLE_S = 1.5  # ARP answers come in this long after the last datagram
RECHECK_S = (
    5.0  # an old address of the moved device is still cached; the sweep's probe of it fails by then
)
DISCARD_PORT = 9
FOLLOW_S = 5.0  # how often follow() checks the IO modules
MAC = re.compile(r"[0-9a-f]{2}(:[0-9a-f]{2}){5}")
NO_MAC = "00:00:00:00:00:00"
# the tablet hotspot (deploy/pc-spbe/jaringan.sh): anyone with its Wi-Fi password is there, so a
# device is never followed onto it (a spoofed MAC would pull a camera's RTSP login to a tablet)
HOTSPOT = IPv4Network("10.42.0.0/24")


def parse_arp(text: str) -> dict[str, str]:
    """IP -> MAC of the complete entries of /proc/net/arp."""
    out: dict[str, str] = {}
    for line in text.splitlines()[1:]:
        cols = line.split()
        if len(cols) < 4:
            continue
        ip, flags, mac = cols[0], int(cols[2], 16), cols[3].lower()
        if flags and mac != NO_MAC and MAC.fullmatch(mac):
            out[ip] = mac
    return out


def read_arp() -> dict[str, str]:
    """The kernel's neighbour table; empty where there is none (a dev Mac)."""
    try:
        return parse_arp(ARP.read_text(encoding="ascii"))
    except OSError:
        return {}


def parse_ip_addr(text: str) -> list[IPv4Interface]:
    """The Ethernet/Wi-Fi IPv4 addresses in `ip -j addr show` (with `-4` it drops link_type); no lo,
    no tunnel (VPN)."""
    out: list[IPv4Interface] = []
    for link in json.loads(text):
        if link.get("link_type") != "ether":
            continue
        for a in link.get("addr_info", []):
            if a.get("family") == "inet":
                iface = IPv4Interface(f"{a['local']}/{a['prefixlen']}")
                if not iface.ip.is_loopback:
                    out.append(iface)
    return out


async def local_addresses() -> list[IPv4Interface]:
    try:
        proc = await asyncio.create_subprocess_exec(
            "ip", "-j", "addr", "show",
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL,
        )  # fmt: skip
        out, _ = await proc.communicate()
        return parse_ip_addr(out.decode()) if proc.returncode == 0 else []
    except (OSError, ValueError):  # no iproute2 (a dev Mac), or output it cannot read
        return []


def sweep_networks(addrs: Iterable[IPv4Interface]) -> list[IPv4Network]:
    out: list[IPv4Network] = []
    for a in addrs:
        if a.ip.is_loopback:
            continue
        net = a.network if a.network.prefixlen >= WIDEST else IPv4Interface(f"{a.ip}/24").network
        if net not in out and not net.overlaps(HOTSPOT):
            out.append(net)
    return out


async def sweep(addrs: list[IPv4Interface]) -> None:
    """One small datagram to every other host of the PC's networks: no privileges needed, the
    kernel ARP-resolves each address before it sends."""
    own = {str(a.ip) for a in addrs}
    targets = [str(ip) for net in sweep_networks(addrs) for ip in net.hosts() if str(ip) not in own]
    if not targets:
        return
    # a socket per batch: a datagram waiting for ARP stays charged to its socket, so one socket's
    # buffer fills after a few hundred silent addresses and every later send fails (Ubuntu 24.04)
    for start in range(0, len(targets), BATCH):
        if start:
            await asyncio.sleep(BATCH_GAP_S)
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.setblocking(False)
            for ip in targets[start : start + BATCH]:
                try:
                    sock.sendto(b"\0", (ip, DISCARD_PORT))
                except OSError:  # unreachable: that address is simply not found
                    pass
    await asyncio.sleep(SETTLE_S)


@dataclass(frozen=True)
class _Moved:
    origin: str  # the configured host it was first found away from
    to: str
    mac: str


class Finder:
    def __init__(
        self,
        state: Path | None,
        clock: Clock | None = None,
        *,
        arp: Callable[[], dict[str, str]] = read_arp,
        addresses: Callable[[], Awaitable[list[IPv4Interface]]] = local_addresses,
        sweeper: Callable[[list[IPv4Interface]], Awaitable[None]] = sweep,
    ) -> None:
        self._state, self._clock = state, clock or SystemClock()
        self._arp, self._addresses, self._sweep = arp, addresses, sweeper
        self._macs: dict[str, str] = {}
        self._moved: dict[str, _Moved] = {}
        self._down: dict[str, datetime] = {}
        self._swept_at: datetime | None = None
        self._lock = asyncio.Lock()
        self._load()

    def learn(self, key: str, host: str) -> None:
        """host just answered as device key: remember its MAC."""
        self._down.pop(key, None)
        mac = self._arp().get(host)
        if mac is None or self._macs.get(key) == mac:
            return
        if key in self._macs:
            log.info("device %s at %s now answers with MAC %s", key, host, mac)
        self._macs[key] = mac
        self._save()

    async def relocate(self, key: str, host: str) -> str | None:
        """The new IP of device key, away from host; None until it has been down DOWN, while its
        MAC is unknown, or when nothing on the network has that MAC."""
        mac = self._macs.get(key)
        if mac is None:
            return None
        now = self._clock.now()
        if now - self._down.setdefault(key, now) < DOWN:
            return None
        async with self._lock:
            if self._swept_at is None or now - self._swept_at >= SWEEP_EVERY:
                self._swept_at = now  # first: a sweep that fails is not tried again at once
                await self._sweep(await self._addresses())
        found = self._at(mac, host)
        if len(found) > 1:  # one is where it is now, the rest addresses it had moments ago
            await asyncio.sleep(RECHECK_S)
            found = self._at(mac, host)
        if len(found) != 1:  # none, or still more than one: guessing could open the wrong barrier
            return None
        new = found[0]
        log.warning("device %s moved: %s -> %s (MAC %s)", key, host, new, mac)
        before = self._moved.get(key)
        origin = before.origin if before is not None and before.to == host else host
        self._moved[key] = _Moved(origin, new, mac)
        self._down.pop(key, None)
        self._save()
        return new

    def _at(self, mac: str, host: str) -> list[str]:
        return sorted(
            ip
            for ip, m in self._arp().items()
            if m == mac and ip != host and IPv4Address(ip) not in HOTSPOT
        )

    def host_for(self, key: str, configured: str) -> str:
        """Where a device set in a read-only file was last found: its configured host unless it
        moved from there, with the MAC it still has."""
        moved = self._moved.get(key)
        if moved is None or moved.origin != configured or self._macs.get(key) != moved.mac:
            return configured
        return moved.to

    def _load(self) -> None:
        if self._state is None or not self._state.exists():
            return
        try:
            data = json.loads(self._state.read_text(encoding="utf-8"))
            macs = {k: v for k, v in data.get("macs", {}).items() if _is_mac(v)}
            moved = {
                k: _Moved(_ip(v["from"]), _ip(v["to"]), v["mac"])
                for k, v in data.get("moved", {}).items()
                if _is_mac(v.get("mac"))
            }
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            log.warning("device finder state %s unreadable: starting empty", self._state)
            return
        self._macs, self._moved = macs, moved

    def _save(self) -> None:
        if self._state is None:
            return
        moved = {k: {"from": m.origin, "to": m.to, "mac": m.mac} for k, m in self._moved.items()}
        data = {"macs": self._macs, "moved": moved}
        try:
            self._state.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp = tempfile.mkstemp(dir=self._state.parent, prefix=".finder-")
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(data, f)
            os.replace(tmp, self._state)
        except OSError:  # a full or read-only disk: the finder still works from memory
            log.exception("device finder state %s not saved", self._state)


def _is_mac(v: Any) -> bool:
    return isinstance(v, str) and MAC.fullmatch(v) is not None


def _ip(v: Any) -> str:
    return str(ipaddress.IPv4Address(v))  # ValueError on anything else


class Followed(Protocol):
    """A device whose host may be switched in memory (the Modbus IO module)."""

    host: str
    ok: bool

    def close(self) -> None: ...


async def follow(finder: Finder, devices: Mapping[str, Followed], prefix: str) -> None:
    """Every FOLLOW_S: learn each answering device, move a lost one to where its MAC went."""
    while True:
        try:
            await follow_once(finder, devices, prefix)
        except Exception:  # the finder must never stop the lanes: try again next round
            log.exception("device finder round failed")
        await asyncio.sleep(FOLLOW_S)


async def follow_once(finder: Finder, devices: Mapping[str, Followed], prefix: str) -> None:
    for dev_id, dev in list(devices.items()):
        key = f"{prefix}:{dev_id}"
        if dev.ok:
            finder.learn(key, dev.host)
        elif (new := await finder.relocate(key, dev.host)) is not None:
            dev.host = new
            dev.close()  # the next request connects to the new host

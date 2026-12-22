"""Fake Electron HW-VX6346KL UHF reader, to try spbe-edge's Electron driver without the hardware.

TCP speaks UHFReader18 frames (docs: ../docs/rfid-electron), UDP the network module's text commands.
Standard library only.

    python tools/fake_electron_reader.py --tag E28068940000501EC0B8F1AA:80
    python tools/fake_electron_reader.py --mode answer --silent-after 20

Console on stdin: add EPC [pct] | del EPC | list | quit
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import random
import sys
import threading
from collections import Counter
from dataclasses import dataclass, field

ADR = 0x00
BROADCAST = 0xFF
MAX_LEN = 96  # protocol 3.1: Len 4..96; replies kept inside the same bound
INVENTORY, SCAN_OUT, UNKNOWN = 0x01, 0xEE, 0x00
OK, INV_DONE, INV_MORE = 0x00, 0x01, 0x03
NO_TAG, BAD_LEN, ILLEGAL, BAD_PARAM = 0xFB, 0xFD, 0xFE, 0xFF
BAND_MAX = (62, 19, 49, 31)  # User, Chinese band2, US, Korea: highest channel N


def crc16(data: bytes) -> int:
    crc = 0xFFFF
    for b in data:
        crc ^= b
        for _ in range(8):
            crc = (crc >> 1) ^ 0x8408 if crc & 1 else crc >> 1
    return crc


def frame(cmd: int, status: int, data: bytes = b"", adr: int = ADR) -> bytes:
    body = bytes([len(data) + 5, adr, cmd, status]) + data
    c = crc16(body)
    return body + bytes([c & 0xFF, c >> 8])


def say(text: str) -> None:
    print(text, flush=True)


@dataclass
class Reader:
    """The reader core's state and command handling (no I/O)."""

    tags: dict[str, int] = field(default_factory=dict)  # EPC hex -> read chance 0..100
    power: int = 30
    region: tuple[int, int] = (0x13, 0x40)  # Chinese band2, channels 0..19
    scantime: int = 10
    wiegand: bytes = bytes([0, 30, 10, 15])
    workmode: bytes = bytes([1, 0x02, 0x04, 0, 1, 0])  # Scan mode, serial/TCP output, beep on
    relay: int = 0
    writes: Counter[str] = field(default_factory=Counter)
    rng: random.Random = field(default_factory=random.Random)

    @property
    def scanning(self) -> bool:
        return self.workmode[0] & 0x03 != 0

    def seen(self) -> list[bytes]:
        return [bytes.fromhex(e) for e, p in self.tags.items() if self.rng.random() * 100 < p]

    def _store(self, name: str, old: object, new: object) -> None:
        self.writes[name] += 1
        same = " (UNCHANGED: needless EEPROM write)" if old == new else ""
        say(f"EEPROM write {name} #{self.writes[name]}: {new}{same}")

    def inventory(self, data: bytes) -> list[bytes]:
        if len(data) not in (0, 2):
            return [frame(INVENTORY, BAD_LEN)]
        if data and data[1] >= 16:
            return [frame(INVENTORY, BAD_PARAM)]
        # shortcut: a TID is a hash of the EPC, AdrTID ignored; enough until a driver reads TIDs
        ids = [hashlib.sha256(e).digest()[: 2 * data[1]] if data else e for e in self.seen()]
        if not ids:
            return [frame(INVENTORY, NO_TAG)]
        chunks: list[list[bytes]] = [[]]
        for i in ids:
            entry = bytes([len(i)]) + i
            if 6 + sum(map(len, chunks[-1])) + len(entry) > MAX_LEN:
                chunks.append([])
            chunks[-1].append(entry)
        last = len(chunks) - 1
        return [
            frame(INVENTORY, INV_DONE if n == last else INV_MORE, bytes([len(c)]) + b"".join(c))
            for n, c in enumerate(chunks)
        ]

    def handle(self, cmd: int, data: bytes) -> list[bytes]:
        """Replies to one well-formed command frame; [] when the reader stays silent."""
        if cmd == INVENTORY:
            return [] if self.scanning else self.inventory(data)  # tag commands not run in Scan
        want = {0x21: 0, 0x22: 2, 0x25: 1, 0x2F: 1, 0x33: 3, 0x35: 6, 0x36: 0, 0x3C: 1}
        if cmd not in want:
            return [frame(UNKNOWN, ILLEGAL)]
        if len(data) != want[cmd]:
            return [frame(cmd, BAD_LEN)]
        if cmd == 0x21:
            info = bytes([2, 36, 0x09, 0x03, *self.region, self.power, self.scantime])
            return [frame(cmd, OK, info)]
        if cmd == 0x22:
            mx, mn = data
            band = (mx >> 6) << 2 | mn >> 6
            if band > 3 or (mn & 0x3F) > (mx & 0x3F) or (mx & 0x3F) > BAND_MAX[band]:
                return [frame(cmd, BAD_PARAM)]
            self._store("region", self.region, (mx, mn))
            self.region = (mx, mn)
        elif cmd == 0x25:
            v = data[0] if data[0] >= 3 else 10
            self._store("scantime", self.scantime, v)
            self.scantime = v
        elif cmd == 0x2F:
            if data[0] > 30:
                return [frame(cmd, BAD_PARAM)]
            self._store("power", self.power, data[0])
            self.power = data[0]
        elif cmd == 0x33:
            say(f"BEEP x{data[2]} ({data[0] * 50} ms on, {data[1] * 50} ms off)")
        elif cmd == 0x35:
            if data[2] > 6:
                return [frame(cmd, BAD_PARAM)]
            self._store("workmode", self.workmode.hex(" "), data.hex(" "))
            self.workmode = data
            say(f"work mode: {['Answer', 'Scan', 'Trigger low', 'Trigger high'][data[0] & 3]}")
        elif cmd == 0x36:
            return [frame(cmd, OK, self.wiegand + self.workmode + bytes([8, 0]))]
        else:
            self.relay = data[0] & 0x03
            say(f"RELAY 1={'on' if data[0] & 1 else 'off'} 2={'on' if data[0] & 2 else 'off'}")
        return [frame(cmd, OK)]


class Server:
    """TCP side: one client at a time, like the real reader."""

    def __init__(self, reader: Reader, silent_after: int = 0) -> None:
        self.reader = reader
        self.silent_after = silent_after
        self.client: asyncio.StreamWriter | None = None

    def drop_client(self) -> None:
        if self.client is not None:
            self.client.close()

    async def _stream(self, w: asyncio.StreamWriter, quiet: asyncio.Event) -> None:
        while True:
            await asyncio.sleep(self.reader.scantime / 10)
            if self.reader.scanning and not quiet.is_set():
                for epc in self.reader.seen():
                    w.write(frame(SCAN_OUT, OK, epc))
                await w.drain()

    async def serve(self, r: asyncio.StreamReader, w: asyncio.StreamWriter) -> None:
        peer = w.get_extra_info("peername")
        if self.client is not None:
            say(f"TCP {peer} refused: one client at a time")
            w.close()
            return
        self.client, quiet, inventories = w, asyncio.Event(), 0
        say(f"TCP client {peer} connected")
        stream = asyncio.create_task(self._stream(w, quiet))
        try:
            while True:
                n = (await r.readexactly(1))[0]
                if not 4 <= n <= MAX_LEN:
                    continue  # out of sync: drop the byte, as a resync would
                body = bytes([n]) + await r.readexactly(n)
                if quiet.is_set() or body[1] not in (ADR, BROADCAST):
                    continue
                if crc16(body[:-2]) != body[-2] | body[-1] << 8:
                    w.write(frame(UNKNOWN, ILLEGAL))
                    continue
                cmd, data = body[2], body[3:-2]
                replies = self.reader.handle(cmd, data)
                if cmd == INVENTORY and replies:
                    if replies[0][3] == NO_TAG:
                        await asyncio.sleep(self.reader.scantime / 10)  # a reader waits ScanTime
                    inventories += 1
                for out in replies:
                    w.write(out)
                await w.drain()
                if self.silent_after and inventories >= self.silent_after:
                    say(f"silent after {inventories} inventories (until the client reconnects)")
                    quiet.set()
        except (asyncio.IncompleteReadError, ConnectionError):
            pass
        finally:
            stream.cancel()
            self.client = None
            w.close()
            say(f"TCP client {peer} gone")


def _octets(v: str, n: int) -> bool:
    parts = v.split(".")
    return len(parts) == n and all(p.isdigit() and int(p) <= 255 for p in parts)


class NetModule(asyncio.DatagramProtocol):
    """UDP side: the serial-to-ethernet module's text commands (electron.id hw-vx-ip-protocol)."""

    def __init__(self, server: Server, tcp_port: int) -> None:
        self.server = server
        self.session: str | None = None  # the host that sent L; later G/S/E/O must come from it
        self.settings = {
            "IP": "192.168.1.190",
            "NM": "255.255.255.0",
            "GI": "192.168.1.1",
            "PN": str(tcp_port),
            "DH": "0",
            "FE": "0.34.112.1.43.49",
            "ON": "",
            "DN": "",
        }
        self.transport: asyncio.DatagramTransport | None = None

    def connection_made(self, transport: asyncio.BaseTransport) -> None:
        assert isinstance(transport, asyncio.DatagramTransport)
        self.transport = transport

    def datagram_received(self, data: bytes, addr: tuple[str | int, int]) -> None:
        reply = self.handle(data.decode("ascii", "replace").rstrip("\r\n"), str(addr[0]))
        if reply is not None and self.transport is not None:
            self.transport.sendto(reply.encode("ascii"), addr)

    def _valid(self, key: str, v: str) -> bool:
        if key in ("IP", "NM", "GI"):
            return _octets(v, 4)
        if key == "FE":
            return _octets(v, 6) and int(v.split(".")[0]) % 2 == 0
        if key == "PN":
            return v.isdigit() and int(v) <= 65534
        if key == "DH":
            return v in ("0", "1")
        return len(v) <= 32 and "/" not in v and v.isprintable()

    def handle(self, text: str, host: str) -> str | None:
        """One command's reply, no CR/LF; None when the module sends nothing."""
        if not text:
            return "C"
        op, arg = text[0], text[1:]
        if op == "X":
            s = self.settings
            ip = "I" if s["DH"] == "1" else "M"
            conn = "C" if self.server.client else "*"
            return f"A{s['FE']}/{s['PN']}/N**{ip}{conn}/**/{s['ON']}/{s['DN']}"
        if op == "L":
            if self.session not in (None, host):
                return "R"
            self.session = host
            return "A"
        if op not in "OGSE":
            return "C"
        if self.session != host:
            return "D"  # no programming session, or another host's
        if op == "O":
            self.session = None
            return "A"
        if op == "E":
            say(f"REBOOT: network settings now {self.settings} (the fake keeps its own ports)")
            self.session = None
            self.server.drop_client()
            return None  # the docs list only D: a reboot answers nothing
        key, value = arg[:2], arg[2:]
        if key not in self.settings:
            return "C"
        if op == "G":
            return "A" + self.settings[key]
        if not self._valid(key, value):
            return "C"
        self.settings[key] = (value.lstrip("0") or "0") if key == "PN" else value
        say(f"UDP set {key}={self.settings[key]} (applies after E)")
        return "A"


def parse_tag(text: str) -> tuple[str, int]:
    epc, _, pct = text.partition(":")
    epc = epc.replace(" ", "").upper()
    bytes.fromhex(epc)  # ValueError on bad hex
    if not 2 <= len(epc) // 2 <= 62 or len(epc) % 2 or not 0 <= int(pct or 100) <= 100:
        raise ValueError(text)
    return epc, int(pct or 100)


def console_line(reader: Reader, line: str) -> bool:
    """Runs one console command; False means quit."""
    words = line.split()
    try:
        if not words:
            pass
        elif words[0] == "add" and len(words) in (2, 3):
            epc, pct = parse_tag(":".join(words[1:]))
            reader.tags[epc] = pct
            say(f"tag {epc} in the field ({pct}%)")
        elif words[0] == "del" and len(words) == 2:
            reader.tags.pop(words[1].upper(), None)
            say(f"tag {words[1].upper()} left")
        elif words[0] == "list":
            say("\n".join(f"{e} {p}%" for e, p in reader.tags.items()) or "no tags")
        elif words[0] == "quit":
            return False
        else:
            say("add EPC [pct] | del EPC | list | quit")
    except ValueError:
        say(f"bad tag: {line.strip()}")
    return True


async def main_async(args: argparse.Namespace) -> None:
    reader = Reader(tags=dict(args.tag))
    if args.mode == "answer":
        reader.workmode = bytes([0, *reader.workmode[1:]])
    server = Server(reader, args.silent_after)
    tcp = await asyncio.start_server(server.serve, args.host, args.port)
    port = tcp.sockets[0].getsockname()[1]
    loop = asyncio.get_running_loop()
    udp_port = "off"
    if args.udp_port >= 0:
        udp, _ = await loop.create_datagram_endpoint(
            lambda: NetModule(server, port), local_addr=(args.host, args.udp_port)
        )
        udp_port = str(udp.get_extra_info("sockname")[1])
    say(f"fake Electron reader: TCP {args.host}:{port}, UDP {udp_port}, mode {args.mode}")
    lines: asyncio.Queue[str] = asyncio.Queue()
    # a daemon thread, so a blocked stdin read never holds up the exit
    threading.Thread(
        target=lambda: [loop.call_soon_threadsafe(lines.put_nowait, x) for x in sys.stdin],
        daemon=True,
    ).start()
    async with tcp:
        while console_line(reader, await lines.get()):
            pass


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=6000, help="TCP port (0 = any free)")
    p.add_argument("--udp-port", type=int, default=65535, help="network module port, -1 = off")
    p.add_argument("--tag", type=parse_tag, action="append", default=[], help="EPC[:pct]")
    p.add_argument("--mode", choices=["scan", "answer"], default="scan", help="the unit ships scan")
    p.add_argument("--silent-after", type=int, default=0, help="stop answering after N inventories")
    try:
        asyncio.run(main_async(p.parse_args()))
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())

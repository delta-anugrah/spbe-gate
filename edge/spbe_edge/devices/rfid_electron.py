"""The Electron HW-VX6346KL v2 UHF reader over TCP (SPEC-EDGE §3.2): its network module bridges the
TCP socket straight to the reader's serial protocol "UHFReader18" (Chafon RRU1861 family), so the
frames below are the serial ones. The edge runs it in Scan mode, the factory one: the reader
inventories by itself and sends a 0xEE frame per tag read, and the edge only listens. Answer mode
(the edge asking Inventory) read the same tag 6 times in 547 polls where Scan mode read it 58 times
in 5 s, same power, band and scan time (pc-spbe-01, 2026-12-23). A 0x21 every HEARTBEAT_S catches a
silent link. The reader sends no RSSI; a tag's strength is the share of recent TICK_S listening
slices that saw it (Strength, STRENGTH_WINDOW). Protocol text: docs/rfid-electron in the pertamina
folder; each guess is marked "unverified"."""

import asyncio
import logging
from collections import deque
from collections.abc import AsyncIterator, Callable, Coroutine
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from spbe_edge.clock import Clock
from spbe_edge.devices.base import TagRead
from spbe_edge.devices.fault import Fault, fault_code

log = logging.getLogger(__name__)

INVENTORY, GET_INFO, SET_REGION, SET_SCAN, SET_POWER = 0x01, 0x21, 0x22, 0x25, 0x2F
BEEP, SET_MODE, GET_MODE, RELAY = 0x33, 0x35, 0x36, 0x3C  # RELAY: from the vendor DLL, not the PDF
MORE = 0x03  # Inventory status: more reply frames follow
SCANNED = 0xEE  # reCmd of a Scan-mode tag frame: Status 0x00, Data the EPC
SCAN_MODE, RS232_OUT, PROTOCOL_6B = 0x01, 0x02, 0x01  # Read_mode Scan; Mode_state bit1, bit0
INVENTORY_SINGLE = 0x05  # Mem_Inven, the factory value; 0x04 (multiple) sends the same frames
TICK_S = 0.2  # one listening slice: a tag's strength is the share of slices that saw it
HEARTBEAT_S = 2.0  # a 0x21 this often, so a link that went silent is dropped
ILLEGAL = 0xFE  # "unrecognized command or CRC error", sent with reCmd 0x00
BAND2 = 0x40  # Chinese band2, Fs = 920.125 + N*0.25 MHz: band bits 00 in MaxFre, 01 in MinFre
BEEP_OFF = 0x04  # Mode_state bit2: 1 beep off
STRENGTH_WINDOW = 2.0  # s
Streams = tuple[asyncio.StreamReader, asyncio.StreamWriter]
Opener = Callable[[str, int], Coroutine[Any, Any, Streams]]
Reply = tuple[int, int, bytes]  # reCmd, Status, Data


class ReaderError(Exception):
    """The reader answered, but not as the protocol says (or the driver is not connected)."""


def crc16(data: bytes | bytearray) -> int:
    crc = 0xFFFF  # the manual's 3.2: preset 0xFFFF, polynomial 0x8408 (reflected)
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = (crc >> 1) ^ 0x8408 if crc & 1 else crc >> 1
    return crc


def frame(cmd: int, data: bytes = b"", adr: int = 0x00) -> bytes:
    """A host command: Len Adr Cmd Data CRC_L CRC_H, Len counting what follows it."""
    body = bytes([len(data) + 4, adr, cmd]) + data
    return body + crc16(body).to_bytes(2, "little")


def _whole(buf: bytearray, at: int = 0) -> bool:
    """A frame with a good CRC starts at buf[at] and is all in buf."""
    size = buf[at] + 1
    if size < 6 or len(buf) < at + size:  # a reply is at least Len Adr reCmd Status CRC CRC
        return False
    raw = buf[at : at + size]
    return crc16(raw[:-2]) == int.from_bytes(raw[-2:], "little")


def frames(buf: bytearray) -> list[Reply]:
    """The complete reader frames at the front of buf, taken off it. A bad CRC drops one byte and
    looks again, as noise or a frame cut mid-way at connect would leave the stream out of step;
    a head that waits for more bytes while a whole frame follows it is noise too."""
    out: list[Reply] = []
    while buf:
        if _whole(buf):
            size = buf[0] + 1
            out.append((buf[2], buf[3], bytes(buf[4 : size - 2])))
            del buf[:size]
        elif len(buf) < buf[0] + 1 and buf[0] >= 5:
            later = next((i for i in range(1, len(buf)) if _whole(buf, i)), None)
            if later is None:
                return out  # most likely a frame still arriving
            del buf[:later]
        else:
            del buf[0]
    return out


def epcs_of(data: bytes) -> list[str]:
    """The EPCs in an Inventory reply's Data: Num, then per tag EPCLen + EPC."""
    out: list[str] = []
    at = 1
    for _ in range(data[0] if data else 0):
        if at >= len(data) or at + 1 + data[at] > len(data):
            break  # a short frame: keep what is whole
        size = data[at]  # unverified: the length is in bytes (the manual says "one byte")
        out.append(data[at + 1 : at + 1 + size].hex().upper())
        at += 1 + size
    return out


@dataclass(frozen=True)
class Settings:
    power_dbm: int  # 0..30
    freq_min_ch: int  # N in 920.125 + N*0.25 MHz, 0..11 (Indonesia 920-923 MHz)
    freq_max_ch: int  # min == max: one fixed frequency, else the reader hops in that range
    scan_time: int  # x100 ms, 3..255
    beep: bool

    def check(self) -> None:
        if not 0 <= self.power_dbm <= 30:
            raise ValueError("power_dbm must be 0..30")
        if not 0 <= self.freq_min_ch <= self.freq_max_ch <= 11:
            raise ValueError("need 0 <= freq_min_ch <= freq_max_ch <= 11")
        if not 3 <= self.scan_time <= 255:
            raise ValueError("scan_time must be 3..255")


def changes(info: bytes, mode: bytes, want: Settings) -> list[tuple[int, bytes]]:
    """The commands that bring the reader to want, given its 0x21 Data and its 6 WorkMode bytes
    (Read_mode .. Tag_Time). Each one writes EEPROM, so an unchanged value is never written."""
    state = (mode[1] | RS232_OUT) & ~PROTOCOL_6B & ~BEEP_OFF | (0 if want.beep else BEEP_OFF)
    inven = mode[2] if mode[2] in (0x04, INVENTORY_SINGLE) else INVENTORY_SINGLE  # EPC frames
    work = bytes([SCAN_MODE, state, inven]) + mode[3:6]
    region = bytes([want.freq_max_ch, BAND2 | want.freq_min_ch])
    out: list[tuple[int, bytes]] = []
    if work != mode[:6]:
        out.append((SET_MODE, work))
    if info[4:6] != region:
        out.append((SET_REGION, region))
    if info[6] != want.power_dbm:
        out.append((SET_POWER, bytes([want.power_dbm])))
    if info[7] != want.scan_time:
        out.append((SET_SCAN, bytes([want.scan_time])))
    return out


class Strength:
    """How often a tag answers: round(100 * slices that saw it / slices) over the last window_s."""

    def __init__(self, window_s: float = STRENGTH_WINDOW) -> None:
        self._window = timedelta(seconds=window_s)
        self._polls: deque[tuple[datetime, frozenset[str]]] = deque()

    def add(self, now: datetime, seen: list[str]) -> dict[str, int]:
        self._polls.append((now, frozenset(seen)))
        while self._polls[0][0] < now - self._window:
            self._polls.popleft()
        polls = [s for _, s in self._polls]
        return {epc: round(100 * sum(epc in s for s in polls) / len(polls)) for epc in seen}


class _Link:
    """One TCP session: a command and its reply, the stream kept in step between them."""

    def __init__(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        self._reader, self._writer, self._buf = reader, writer, bytearray()
        self._pending: deque[Reply] = deque()
        self.scanned: list[str] = []  # EPCs of the Scan-mode frames read so far, taken by listen()

    def _keep(self, reply: Reply) -> bool:
        """A Scan-mode tag frame goes to scanned (True); anything else is the caller's."""
        if reply[0] == SCANNED and reply[1] == 0x00 and reply[2]:
            self.scanned.append(reply[2].hex().upper())
            return True
        return False

    async def ask(self, cmd: int, data: bytes, wait_s: float) -> list[Reply]:
        """Every reply frame to cmd (more than one while Inventory says MORE). TimeoutError when
        the reader does not finish in wait_s; Scan-mode tag frames meanwhile go to scanned, frames
        for other commands are skipped."""
        while self._pending:
            self._keep(self._pending.popleft())
        self._writer.write(frame(cmd, data))
        await self._writer.drain()
        async with asyncio.timeout(wait_s):
            out: list[Reply] = []
            while True:
                reply = await self._next()
                if self._keep(reply):
                    continue
                if reply[0] == 0x00 and reply[1] == ILLEGAL:
                    return [reply]
                if reply[0] != cmd:
                    continue
                out.append(reply)
                if cmd != INVENTORY or reply[1] != MORE:
                    return out

    async def listen(self, seconds: float) -> list[str]:
        """The EPCs of the tag frames read in the next seconds (and before), each once."""
        try:
            async with asyncio.timeout(seconds):
                while True:
                    self._keep(await self._next())
        except TimeoutError:
            pass
        seen = list(dict.fromkeys(self.scanned))
        self.scanned.clear()
        return seen

    async def _next(self) -> Reply:
        while not self._pending:
            data = await self._reader.read(1024)
            if not data:
                raise ConnectionResetError("the reader closed the connection")
            self._buf += data
            self._pending.extend(frames(self._buf))
        return self._pending.popleft()


Action = tuple[int, bytes, asyncio.Future[None]]


class ElectronTcpReader:
    """One reader at host:port. reads() connects, sets the reader up, then polls Inventory; after a
    dropped, refused or silent connection it tries again every retry_s until stop(). connected,
    error, firmware and power_dbm_actual tell the Reader RFID page how it goes."""

    def __init__(
        self,
        host: str,
        port: int,
        clock: Clock,
        power_dbm: int = 30,
        beep: bool = True,  # the owner's choice (2026-12-22); unverified: may beep every read
        retry_s: float = 2.0,
        opener: Opener = asyncio.open_connection,
        freq_min_ch: int = 0,
        freq_max_ch: int = 11,
        scan_time: int = 3,
        strength_window_s: float = STRENGTH_WINDOW,
        reply_s: float = 1.0,  # slack on top of the scan time before a reply counts as missing
        tick_s: float = TICK_S,
        heartbeat_s: float = HEARTBEAT_S,
    ) -> None:
        self.settings = Settings(power_dbm, freq_min_ch, freq_max_ch, scan_time, beep)
        self.settings.check()
        self.host, self.port = host, port
        self.connected = False
        self.error: Fault | None = None  # a code, never the exception text (devices/fault.py)
        self.firmware: str | None = None  # "2.36", from 0x21
        self.power_dbm_actual: int | None = None  # what 0x21 reports after setup
        self._clock, self._retry_s, self._open = clock, retry_s, opener
        self._reply_s, self._tick_s, self._beat_s = reply_s, tick_s, heartbeat_s
        self._strength = Strength(strength_window_s)
        self._actions: deque[Action] = deque()
        self._writer: asyncio.StreamWriter | None = None
        self._stopped = False
        self._wait_s = 1.0 + reply_s  # until 0x21 tells: the factory scan time is 10 (1 s)

    async def start(self) -> None:
        """Nothing to do: reads() connects, so a reader that is off does not hold the others up."""

    async def stop(self) -> None:
        self._stopped = True
        if self._writer is not None:
            self._writer.close()

    async def set_relay(self, relay1: bool, relay2: bool) -> None:
        """Relay 1 and 2 (True = closed), sent between two polls. Unverified: bit0/bit1 as in the
        vendor DLL's SetRelay, and an answer with reCmd 0x3C."""
        await self._act(RELAY, bytes([int(relay1) | int(relay2) << 1]))

    async def test_beep(self, times: int = 1) -> None:
        """Buzzer and LED: times x (100 ms on, 100 ms off), sent between two polls."""
        if not 1 <= times <= 255:
            raise ValueError("times must be 1..255")
        await self._act(BEEP, bytes([2, 2, times]))

    async def _act(self, cmd: int, data: bytes) -> None:
        if not self.connected:
            raise ReaderError("RFID reader not connected")
        done: asyncio.Future[None] = asyncio.get_running_loop().create_future()
        self._actions.append((cmd, data, done))
        await done

    async def reads(self) -> AsyncIterator[TagRead]:
        while not self._stopped:
            try:
                async for read in self._session():
                    yield read
            except (OSError, ConnectionError, ReaderError) as e:
                if self.error is None:  # once per outage, not every retry
                    log.warning("RFID reader %s:%s: %r", self.host, self.port, e)
                self.error = fault_code(e)
            self.connected = False
            self._fail_actions()
            if not self._stopped:
                await asyncio.sleep(self._retry_s)

    async def _session(self) -> AsyncIterator[TagRead]:
        reader, writer = await self._open(self.host, self.port)
        self._writer = writer
        link = _Link(reader, writer)
        try:
            await self._setup(link)
            self.connected, self.error = True, None
            beat = asyncio.get_running_loop().time()
            while not self._stopped:
                await self._run_actions(link)
                if asyncio.get_running_loop().time() - beat >= self._beat_s:
                    await self._ask(link, GET_INFO)  # TimeoutError on a silent link: reconnect
                    beat = asyncio.get_running_loop().time()
                seen = await link.listen(self._tick_s)
                now = self._clock.now()
                for epc, pct in self._strength.add(now, seen).items():
                    yield TagRead(epc=epc, antenna=1, rssi=None, ts=now, strength=pct)
        finally:
            writer.close()

    async def _ask(self, link: _Link, cmd: int, data: bytes = b"") -> bytes:
        """Data of a reader-defined command's reply; ReaderError on any status but 0x00."""
        (_, status, out), *_ = await link.ask(cmd, data, self._wait_s)
        if status:
            raise ReaderError(f"command 0x{cmd:02X}: status 0x{status:02X}")
        return out

    async def _info(self, link: _Link) -> bytes:
        info = await self._ask(link, GET_INFO)
        if len(info) < 8:
            raise ReaderError(f"0x21 answered {len(info)} bytes")
        self._wait_s = info[7] / 10 + self._reply_s
        return info

    async def _setup(self, link: _Link) -> None:
        info = await self._info(link)
        mode = await self._ask(link, GET_MODE)
        if len(mode) < 10:
            raise ReaderError(f"0x36 answered {len(mode)} bytes")
        for cmd, data in changes(info, mode[4:10], self.settings):
            log.info("RFID reader %s: writing 0x%02X %s", self.host, cmd, data.hex())
            try:
                await self._ask(link, cmd, data)
            except ReaderError as e:  # a refused setting must not stop the gate reading tags
                log.warning("RFID reader %s: %s", self.host, e)
        info = await self._info(link)
        self.firmware = f"{info[0]}.{info[1]:02d}"  # unverified: the minor byte is decimal
        self.power_dbm_actual = info[6] if info[6] <= 30 else None  # 0xFF: power unknown

    async def _run_actions(self, link: _Link) -> None:
        while self._actions:
            cmd, data, done = self._actions.popleft()
            try:
                await self._ask(link, cmd, data)
            except ReaderError as e:
                if not done.done():
                    done.set_exception(e)
                continue
            except BaseException:
                self._actions.appendleft((cmd, data, done))  # the session ends: failed below
                raise
            if not done.done():
                done.set_result(None)

    def _fail_actions(self) -> None:
        while self._actions:
            _, _, done = self._actions.popleft()
            if not done.done():
                done.set_exception(ReaderError("RFID reader disconnected"))

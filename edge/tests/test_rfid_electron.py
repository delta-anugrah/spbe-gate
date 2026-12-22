"""The Electron HW-VX6346KL reader (UHFReader18 over TCP): frames and CRC against the manual's own
examples, and Scan-mode sessions against a fake reader on a local socket."""

import asyncio
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from spbe_edge.clock import FakeClock
from spbe_edge.devices.base import TagRead
from spbe_edge.devices.rfid_electron import (
    ElectronTcpReader,
    ReaderError,
    Settings,
    Strength,
    changes,
    crc16,
    epcs_of,
    frame,
    frames,
)

T0 = datetime(2026, 12, 22, 3, 0, tzinfo=UTC)
EPC = "E28068940000402E67B259DD"
EPC2 = "300833B2DDD9014000000001"
# Version 2.36, Type 0x09, Tr_Type 0x03, band2 ch 11..0, 30 dBm, scan time 3
INFO_OK = bytes([2, 36, 0x09, 0x03, 0x0B, 0x40, 30, 3])
# Wiegand (4), Read_mode Scan, Mode_state RS232 + beep on, Mem_Inven 0x05 .. accuracy, offset
MODE_OK = bytes([0, 30, 10, 15, 0x01, 0x02, 0x05, 0, 1, 0, 8, 0])
WANT = Settings(30, 0, 11, 3, True)


def reply(cmd: int, status: int, data: bytes = b"") -> bytes:
    return frame(cmd, bytes([status]) + data)  # Len = len(Data) + 5, as a reply's


def tags(*epcs: str) -> bytes:
    out = bytes([len(epcs)])
    for epc in epcs:
        raw = bytes.fromhex(epc)
        out += bytes([len(raw)]) + raw
    return out


def test_frames_match_the_manuals_examples() -> None:
    assert frame(0x21).hex(" ") == "04 00 21 d9 6a"
    assert frame(0x01).hex(" ") == "04 00 01 db 4b"
    assert frame(0x2F, bytes([20])).hex(" ") == "05 00 2f 14 28 9b"
    assert frame(0x36).hex(" ") == "04 00 36 e7 0e"
    assert crc16(bytes.fromhex("04 00 21")) == 0x6AD9


def test_frames_resync_after_noise_and_skip_nothing_whole() -> None:
    scan = reply(0xEE, 0x00, bytes.fromhex(EPC))  # a Scan-mode frame left in the stream
    want = reply(0x01, 0x01, tags(EPC))
    buf = bytearray(b"\x07\x13\xff" + scan + b"\x02" + want[:5])

    assert frames(buf) == [(0xEE, 0x00, bytes.fromhex(EPC))]
    buf += want[5:]
    assert frames(buf) == [(0x01, 0x01, tags(EPC))]
    assert not buf


def test_epcs_of_an_inventory_reply_and_a_short_one() -> None:
    assert epcs_of(tags(EPC, EPC2)) == [EPC, EPC2]
    assert epcs_of(tags(EPC, EPC2)[:-3]) == [EPC]
    assert epcs_of(b"") == []


def test_setup_writes_only_what_differs() -> None:
    assert changes(INFO_OK, MODE_OK[4:10], WANT) == []

    answer = bytes([0x00, 0x04, 0x02, 0, 1, 0])  # Answer mode, Wiegand out, beep off, TID memory
    info = bytes([2, 36, 9, 3, 0x3E, 0x80, 20, 10])  # US band, 20 dBm, scan time 10
    assert changes(info, answer, WANT) == [
        (0x35, bytes([0x01, 0x02, 0x05, 0, 1, 0])),
        (0x22, bytes([0x0B, 0x40])),
        (0x2F, bytes([30])),
        (0x25, bytes([3])),
    ]
    one = Settings(30, 4, 4, 3, False)  # one fixed frequency, 921.125 MHz; beep off
    assert changes(INFO_OK, MODE_OK[4:10], one) == [
        (0x35, bytes([0x01, 0x06, 0x05, 0, 1, 0])),
        (0x22, bytes([0x04, 0x44])),
    ]


def test_strength_is_the_share_of_recent_polls() -> None:
    s = Strength(2.0)
    for k, seen in enumerate([[EPC], [EPC, EPC2], [], [EPC]]):
        out = s.add(T0 + timedelta(seconds=0.3 * k), seen)
    assert out == {EPC: 75}
    assert s.add(T0 + timedelta(seconds=3), [EPC2]) == {EPC2: 100}  # the old polls fell out


def test_settings_out_of_range_are_refused() -> None:
    with pytest.raises(ValueError):
        ElectronTcpReader("h", 1, FakeClock(T0), freq_min_ch=5, freq_max_ch=4)
    with pytest.raises(ValueError):
        ElectronTcpReader("h", 1, FakeClock(T0), power_dbm=31)


class FakeReader:
    """Answers like the manual says; after each answer it sends the next frames of scans (the tags
    it read since, as a reader in Scan mode streams them), or none."""

    def __init__(self, info: bytes = INFO_OK, mode: bytes = MODE_OK) -> None:
        self.info, self.mode = bytearray(info), bytearray(mode)
        self.scans: list[list[bytes]] = []
        self.got: list[bytes] = []
        self.sessions = 0
        self.silent_sessions = 0
        self.prefix = b""  # sent at connect, before any answer (a reader left streaming)

    async def serve(self, r: asyncio.StreamReader, w: asyncio.StreamWriter) -> None:
        self.sessions += 1
        if self.sessions <= self.silent_sessions:
            await asyncio.sleep(5)
            w.close()
            return
        w.write(self.prefix)
        while head := await r.read(1):
            body = await r.readexactly(head[0])
            self.got.append(head + body)
            w.write(b"".join(self.answer(body[1], body[2:-2])))
            beats = [f[2] for f in self.got if f[2] in (0x21, 0x36)]
            after = beats[beats.index(0x36) + 1 :] if 0x36 in beats else []
            after_setup = after.count(0x21) >= 2
            if self.scans and body[1] == 0x21 and after_setup and self.mode[4] & 0x03 == 0x01:
                w.write(b"".join(self.scans.pop(0)))
            await w.drain()

    def answer(self, cmd: int, data: bytes) -> list[bytes]:
        if cmd == 0x21:
            return [reply(0x21, 0, bytes(self.info))]
        if cmd == 0x36:
            return [reply(0x36, 0, bytes(self.mode))]
        if cmd == 0x2F:
            self.info[6] = data[0]
        elif cmd == 0x22:
            self.info[4:6] = data
        elif cmd == 0x25:
            self.info[7] = data[0]
        elif cmd == 0x35:
            self.mode[4:10] = data
        return [reply(cmd, 0)]

    def commands(self) -> list[int]:
        return [f[2] for f in self.got]


async def started(fake: FakeReader, **kw: Any) -> tuple[ElectronTcpReader, asyncio.Server]:
    server = await asyncio.start_server(fake.serve, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    kw = {"tick_s": 0.02, "heartbeat_s": 0, **kw}  # a 0x21 every slice: the fake's cue to stream
    return ElectronTcpReader("127.0.0.1", port, FakeClock(T0), **kw), server


def scanned(*epcs: str) -> list[bytes]:
    return [reply(0xEE, 0x00, bytes.fromhex(epc)) for epc in epcs]


async def test_a_reader_already_set_up_gets_only_reads() -> None:
    fake = FakeReader()
    fake.prefix = reply(0xEE, 0x00, bytes.fromhex(EPC))[:7]  # connected mid-frame
    fake.scans = [scanned(EPC, EPC, EPC2)]
    reader, server = await started(fake)
    reads = aiter(reader.reads())

    first = await asyncio.wait_for(anext(reads), 5)
    second = await asyncio.wait_for(anext(reads), 5)

    assert fake.commands()[:3] == [0x21, 0x36, 0x21]  # no 0x35, 0x22, 0x2F or 0x25
    assert set(fake.commands()) == {0x21, 0x36}  # then only the heartbeat
    assert (first.epc, second.epc) == (EPC, EPC2)
    assert (first.antenna, first.rssi, first.strength, first.ts) == (1, None, 100, T0)
    assert (reader.connected, reader.error, reader.firmware) == (True, None, "2.36")
    assert reader.power_dbm_actual == 30
    await reader.stop()
    server.close()


async def test_a_reader_in_other_settings_is_brought_to_them() -> None:
    answer = bytes([0, 30, 10, 15, 0x00, 0x06, 0x05, 0, 1, 0, 8, 0])  # Answer mode, beep off
    fake = FakeReader(bytes([2, 36, 9, 3, 0x31, 0x80, 20, 10]), answer)  # US band, 20 dBm
    fake.scans = [scanned(EPC)]
    reader, server = await started(fake, power_dbm=26)

    await asyncio.wait_for(anext(aiter(reader.reads())), 5)

    assert fake.got[2:6] == [
        frame(0x35, bytes([0x01, 0x02, 0x05, 0, 1, 0])),  # Scan mode, beep on (the default)
        frame(0x22, bytes([0x0B, 0x40])),
        frame(0x2F, bytes([26])),
        frame(0x25, bytes([3])),
    ]
    assert reader.power_dbm_actual == 26
    await reader.stop()
    server.close()


async def test_an_action_goes_out_between_two_slices() -> None:
    fake = FakeReader()
    fake.scans = [scanned(EPC)] * 50
    reader, server = await started(fake)
    reads = aiter(reader.reads())
    await asyncio.wait_for(anext(reads), 5)
    consume = asyncio.ensure_future(_drain(reads))

    await asyncio.wait_for(reader.set_relay(True, False), 5)
    await asyncio.wait_for(reader.test_beep(2), 5)

    sent = [f for f in fake.got if f[2] in (0x3C, 0x33)]
    assert sent == [frame(0x3C, b"\x01"), frame(0x33, bytes([2, 2, 2]))]
    at = fake.got.index(sent[0])
    assert fake.got[at - 1][2] == 0x21 and fake.got[at + 1][2] in (0x21, 0x33)
    await reader.stop()
    consume.cancel()
    server.close()


async def test_an_action_without_a_connection_is_refused() -> None:
    reader = ElectronTcpReader("127.0.0.1", 9, FakeClock(T0))
    with pytest.raises(ReaderError):
        await reader.set_relay(False, False)


async def _drain(reads: AsyncIterator[TagRead]) -> None:
    async for _ in reads:
        pass


async def test_empty_slices_yield_nothing_and_strength_counts_them() -> None:
    fake = FakeReader()
    hit = scanned(EPC)
    fake.scans = [hit, hit, [], hit]
    reader, server = await started(fake)
    reads = aiter(reader.reads())

    got = [(await asyncio.wait_for(anext(reads), 5)).strength for _ in range(3)]

    assert got[:2] == [100, 100]  # FakeClock stands still: every slice is in the window
    assert got[2] < 100  # a slice without the tag pulls it down
    await reader.stop()
    server.close()


async def test_a_silent_reader_is_dropped_and_opened_again() -> None:
    fake = FakeReader()
    fake.silent_sessions = 1
    fake.scans = [scanned(EPC)]
    reader, server = await started(fake, retry_s=0.01, reply_s=0.1)

    read = await asyncio.wait_for(anext(aiter(reader.reads())), 5)

    assert read.epc == EPC and fake.sessions == 2
    assert (reader.connected, reader.error) == (True, None)
    await reader.stop()
    server.close()


async def test_a_reader_it_cannot_reach_is_an_error_not_a_crash() -> None:
    reader = ElectronTcpReader("127.0.0.1", 9, FakeClock(T0), retry_s=0.01)  # nothing on 9
    pending = asyncio.ensure_future(anext(aiter(reader.reads())))

    for _ in range(500):  # Windows refuses a loopback connect only after ~2 s
        if reader.error:
            break
        await asyncio.sleep(0.01)
    await reader.stop()

    assert reader.connected is False and reader.error == "UNREACHABLE"
    pending.cancel()

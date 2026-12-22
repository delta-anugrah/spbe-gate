"""The gate's UHF reader over TCP (driver uhf_tcp, SPEC-EDGE §3.2): its frames as captured from the
real reader (firmware V1.32, C:/Vicki/riset/rfid-gate), and a session over a local socket."""

import asyncio
from datetime import UTC, datetime

from spbe_edge.clock import FakeClock
from spbe_edge.devices.base import TagRead
from spbe_edge.devices.rfid_uhf import UhfTcpReader, checksum, frames, tag_of

# a "no tag" answer to a poll, then one tag streamed in Active mode
REAL = bytes.fromhex(
    "CC FF FF 10 01 01 0E 16  CC FF FF 20 05 10 00 30 00 E2 80 68 94 00 00 40 2E 67 B2 59 DD CB EB"
)
EPC = "E28068940000402E67B259DD"
T0 = datetime(2026, 12, 15, 3, 0, tzinfo=UTC)


def test_the_checksum_is_the_manuals() -> None:
    assert checksum(bytes.fromhex("CC0201B12204BB120203")) == 0x88  # the manual's example


def test_frames_are_taken_off_the_stream_and_a_tag_read_out_of_them() -> None:
    buf = bytearray(REAL)

    tags = [tag_of(cid1, info) for cid1, info in frames(buf)]

    assert tags == [None, (1, EPC, -53)]  # antenna 0 on the wire is the first; RSSI 0xCB is -53 dBm
    assert not buf


def test_a_frame_cut_in_two_waits_for_its_end_and_noise_is_skipped() -> None:
    buf = bytearray(b"\x00\x01" + REAL[8:20])

    assert frames(buf) == []
    buf += REAL[20:]
    assert [tag_of(c, i) for c, i in frames(buf)] == [(1, EPC, -53)]


async def test_reads_tags_the_reader_sends_and_says_whether_it_is_connected() -> None:
    async def serve(_r: asyncio.StreamReader, w: asyncio.StreamWriter) -> None:
        w.write(REAL)
        await w.drain()
        await asyncio.sleep(1)
        w.close()

    server = await asyncio.start_server(serve, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    reader = UhfTcpReader("127.0.0.1", port, FakeClock(T0))
    await reader.start()

    read = await asyncio.wait_for(anext(aiter(reader.reads())), 5)

    assert read == TagRead(EPC, 1, -53, T0, 80)
    assert (reader.connected, reader.error) == (True, None)
    await reader.stop()
    server.close()


async def test_a_reader_it_cannot_reach_is_an_error_not_a_crash() -> None:
    reader = UhfTcpReader("127.0.0.1", 9, FakeClock(T0), retry_s=0.01)  # nothing listens on 9
    await reader.start()
    reads = aiter(reader.reads())
    pending = asyncio.ensure_future(anext(reads))

    for _ in range(500):  # Windows refuses a loopback connect only after ~2 s
        if reader.error:
            break
        await asyncio.sleep(0.01)
    await reader.stop()

    assert reader.connected is False and reader.error == "UNREACHABLE"  # a code, not the errno text
    pending.cancel()


async def test_a_connection_that_stays_silent_is_opened_again() -> None:
    sessions = 0

    async def serve(_r: asyncio.StreamReader, w: asyncio.StreamWriter) -> None:
        nonlocal sessions
        sessions += 1
        if sessions > 1:  # the first link stays up and mute, as on pc-spbe-01
            w.write(REAL)
            await w.drain()
        await asyncio.sleep(1)
        w.close()

    server = await asyncio.start_server(serve, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    reader = UhfTcpReader("127.0.0.1", port, FakeClock(T0), retry_s=0.01, idle_s=0.1)

    read = await asyncio.wait_for(anext(aiter(reader.reads())), 5)

    assert read == TagRead(EPC, 1, -53, T0, 80) and sessions == 2
    assert (reader.connected, reader.error) == (True, None)  # a quiet reopen: no fault, no red lamp
    await reader.stop()
    server.close()

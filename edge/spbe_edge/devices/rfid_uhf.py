"""The gate's UHF reader over TCP (driver uhf_tcp, SPEC-EDGE §3.2), in TCP Server + Active mode: it
streams each tag it reads; the edge only listens, as any command pauses the inventory. Protocol:
the vendor's "New 900MHz Reader Control Protocol" v1.1, as firmware V1.32 actually sends it."""

import asyncio
import logging
from collections.abc import AsyncIterator, Callable, Coroutine
from typing import Any

from spbe_edge.clock import Clock
from spbe_edge.devices.base import TagRead
from spbe_edge.devices.fault import Fault, fault_code

log = logging.getLogger(__name__)

SOI = 0xCC
HEAD = 7  # SOI, ADR(2), CID1, RTN, LEN ... CHK: a frame is HEAD + LEN bytes
TAG = 0x20  # the Active-mode tag frame (not in the manual): antenna, PC(2), EPC, RSSI
Streams = tuple[asyncio.StreamReader, asyncio.StreamWriter]
Opener = Callable[[str, int], Coroutine[Any, Any, Streams]]


def checksum(data: bytes) -> int:
    return -sum(data) & 0xFF  # (~sum)+1 mod 256, the manual's 2.3


def frames(buf: bytearray) -> list[tuple[int, bytes]]:
    """The complete frames at the front of buf, taken off it, as (CID1, INFO)."""
    out: list[tuple[int, bytes]] = []
    while (start := buf.find(SOI)) >= 0:
        del buf[:start]
        if len(buf) < HEAD or len(buf) < HEAD + buf[5]:
            return out
        frame = bytes(buf[: HEAD + buf[5]])
        if checksum(frame[:-1]) != frame[-1]:
            del buf[0]  # a stray 0xCC in the noise: look for the next one
            continue
        del buf[: len(frame)]
        out.append((frame[3], frame[6:-1]))
    buf.clear()
    return out


def tag_of(cid1: int, info: bytes) -> tuple[int, str, int] | None:
    """(antenna from 1, EPC in hex, RSSI in dBm) of a tag frame; None for any other frame."""
    if cid1 != TAG or len(info) <= 4:
        return None
    rssi = info[-1] - 256 if info[-1] > 127 else info[-1]  # a signed byte
    return info[0] + 1, info[3:-1].hex().upper(), rssi


class UhfTcpReader:
    """One reader at host:port. reads() connects, and after a dropped or refused connection tries
    again every retry_s until stop(); connected and error tell the Reader RFID page how it goes."""

    def __init__(
        self,
        host: str,
        port: int,
        clock: Clock,
        retry_s: float = 2.0,
        opener: Opener = asyncio.open_connection,
    ) -> None:
        self.host, self.port = host, port
        self.connected = False
        self.error: Fault | None = None  # a code, never the exception text (devices/fault.py)
        self._clock, self._retry_s, self._open = clock, retry_s, opener
        self._writer: asyncio.StreamWriter | None = None
        self._stopped = False

    async def start(self) -> None:
        """Nothing to do: reads() connects, so a reader that is off does not hold the others up."""

    async def stop(self) -> None:
        self._stopped = True
        if self._writer is not None:
            self._writer.close()

    async def reads(self) -> AsyncIterator[TagRead]:
        while not self._stopped:
            try:
                async for read in self._session():
                    yield read
            except (OSError, ConnectionError) as e:
                if self.error is None:  # once per outage, not every retry
                    log.warning("RFID reader %s:%s: %r", self.host, self.port, e)
                self.error = fault_code(e)
            self.connected = False
            if not self._stopped:
                await asyncio.sleep(self._retry_s)

    async def _session(self) -> AsyncIterator[TagRead]:
        reader, self._writer = await self._open(self.host, self.port)
        self.connected, self.error = True, None
        buf = bytearray()
        while not self._stopped:
            data = await reader.read(1024)
            if not data:
                raise ConnectionResetError("the reader closed the connection")
            buf += data
            for cid1, info in frames(buf):
                if (tag := tag_of(cid1, info)) is not None:
                    antenna, epc, rssi = tag
                    yield TagRead(epc, antenna, rssi, self._clock.now())

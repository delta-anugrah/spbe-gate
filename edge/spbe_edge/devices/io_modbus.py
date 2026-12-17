"""Modbus TCP IO module (SPEC-EDGE §3.1): any standard device (Advantech ADAM-6000, Waveshare, ...).
A coil is a relay (the barrier), a discrete input a loop detector, both numbered from 0 as the
protocol addresses them. Only two function codes: write single coil (05), read discrete inputs
(02). One connection per module, shared by its lanes, one request at a time; every call has a
timeout, a dropped connection is opened again on the next call, at most once per backoff while
the module stays away."""

import asyncio
import logging
import struct
import time

log = logging.getLogger(__name__)

WRITE_COIL, READ_INPUTS = 0x05, 0x02
BACKOFF_S = (1.0, 2.0, 5.0, 10.0)  # between reconnects while the module stays away


class ModbusError(Exception):
    """The module answered with a Modbus exception, or something that is not an answer."""


class ModbusTcpIoModule:
    def __init__(self, host: str, port: int, unit: int, timeout_s: float = 1.0) -> None:
        self.host, self.port, self.unit, self.timeout_s = host, port, unit, timeout_s
        self.ok = False  # the last request was answered: /api/health shows it
        self._conn: tuple[asyncio.StreamReader, asyncio.StreamWriter] | None = None
        self._lock = asyncio.Lock()
        self._tid = 0
        self._failures = 0
        self._retry_at = 0.0  # monotonic; no reconnect before it, except for a barrier command

    async def pulse(self, coil: int, ms: int) -> None:
        await self.set_coil(coil, True)
        try:
            await asyncio.sleep(ms / 1000)
        finally:  # a relay left on holds the barrier open: the safe way to fail
            await self.set_coil(coil, False)

    async def set_coil(self, coil: int, on: bool) -> None:
        pdu = struct.pack(">BHH", WRITE_COIL, coil, 0xFF00 if on else 0x0000)
        if await self._request(pdu, urgent=True) != pdu:  # the answer echoes the request
            raise ModbusError(f"coil {coil}: unexpected answer")

    async def read_input(self, idx: int, fresh: bool = False) -> bool:  # every read is fresh
        answer = await self._request(struct.pack(">BHH", READ_INPUTS, idx, 1))
        if len(answer) < 3 or answer[0] != READ_INPUTS or answer[1] < 1:
            raise ModbusError(f"input {idx}: unexpected answer")
        return bool(answer[2] & 1)

    def close(self) -> None:
        if self._conn is not None:
            self._conn[1].close()
            self._conn = None

    async def _request(self, pdu: bytes, *, urgent: bool = False) -> bytes:
        """The answer's PDU; raises on a timeout, a lost connection or a Modbus exception."""
        async with self._lock:
            if self._conn is None and not urgent and time.monotonic() < self._retry_at:
                raise ConnectionError(f"io module {self.host}:{self.port} unreachable, waiting")
            try:
                async with asyncio.timeout(self.timeout_s):
                    answer = await self._exchange(pdu)
            except (OSError, TimeoutError, ModbusError, asyncio.IncompleteReadError) as e:
                self._down(e)
                raise
            except asyncio.CancelledError:
                self.close()  # a half-read answer would answer the next request
                raise
            if self._failures:
                log.info("io module %s:%s reachable again", self.host, self.port)
            self.ok, self._failures = True, 0
            if answer[0] == pdu[0] | 0x80:
                raise ModbusError(f"exception code {answer[1] if len(answer) > 1 else '?'}")
            return answer

    async def _exchange(self, pdu: bytes) -> bytes:
        if self._conn is None:
            self._conn = await asyncio.open_connection(self.host, self.port)
        reader, writer = self._conn
        self._tid = (self._tid + 1) & 0xFFFF
        writer.write(struct.pack(">HHHB", self._tid, 0, len(pdu) + 1, self.unit) + pdu)
        await writer.drain()
        tid, proto, length, _unit = struct.unpack(">HHHB", await reader.readexactly(7))
        if tid != self._tid or proto != 0 or not 2 <= length <= 254:
            raise ModbusError("answer does not match the request")
        return await reader.readexactly(length - 1)

    def _down(self, e: BaseException) -> None:
        """Drop the connection; the next call opens it again, after the backoff."""
        self.close()
        if self._failures == 0:
            log.warning("io module %s:%s unreachable: %r", self.host, self.port, e)
        self.ok = False
        self._retry_at = time.monotonic() + BACKOFF_S[min(self._failures, len(BACKOFF_S) - 1)]
        self._failures += 1

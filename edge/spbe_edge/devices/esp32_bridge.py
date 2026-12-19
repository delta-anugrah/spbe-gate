"""A developer's way to the ESP32 relay from the tablet or a laptop: the hotspot keeps its clients
apart (ap_isolate, jaringan.sh), so while switched on the PC listens on its hotspot address and
passes every TCP connection to the ESP32. It switches itself off after a while, and is off after
an edge restart."""

import asyncio
import contextlib
import logging
from dataclasses import dataclass
from datetime import datetime

from spbe_edge.devices.timed_listener import TimedListener

log = logging.getLogger(__name__)

BIND_HOST = "10.42.0.1"  # the PC on the tablet hotspot (jaringan.sh HOTSPOT_IP)
BIND_PORT = 8037  # opened to the hotspot only (kunci.sh)
MINUTES = 60
CONNECT_TIMEOUT_S = 5.0
CHUNK = 65536


@dataclass(frozen=True)
class BridgeState:
    active: bool
    until: datetime | None  # UTC, when it switches itself off
    listen: str  # host:port the tablet opens


class Esp32Bridge(TimedListener):
    name = "bridge"

    def __init__(self, bind_host: str = BIND_HOST, bind_port: int = BIND_PORT) -> None:
        super().__init__(bind_host, bind_port)
        self._target = ("", 0)
        self._pipes: set[asyncio.Task[None]] = set()

    def state(self) -> BridgeState:
        return BridgeState(
            self._server is not None, self._until, f"{self._bind[0]}:{self._bind[1]}"
        )

    async def start(self, target_host: str, target_port: int, minutes: float = MINUTES) -> None:
        """Listen (again) and pass connections to target; a second start renews the time."""
        async with self._lock:
            self._target = (target_host, target_port)
            await self._open(minutes)
        log.warning("esp32 bridge on %s:%s -> %s:%s", *self._bind, target_host, target_port)

    def _closing(self) -> None:
        for pipe in list(self._pipes):
            pipe.cancel()

    async def _serve(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        task = asyncio.current_task()
        assert task is not None
        self._pipes.add(task)
        try:
            up_r, up_w = await asyncio.wait_for(
                asyncio.open_connection(*self._target), CONNECT_TIMEOUT_S
            )
        except (OSError, TimeoutError):
            log.info("esp32 bridge: %s:%s does not answer", *self._target)
            writer.close()
            self._pipes.discard(task)
            return
        try:
            await asyncio.gather(_copy(reader, up_w), _copy(up_r, writer))
        finally:
            for w in (writer, up_w):
                w.close()
            self._pipes.discard(task)


async def _copy(src: asyncio.StreamReader, dst: asyncio.StreamWriter) -> None:
    with contextlib.suppress(ConnectionError):
        while data := await src.read(CHUNK):
            dst.write(data)
            await dst.drain()
    with contextlib.suppress(OSError):
        if dst.can_write_eof():
            dst.write_eof()

"""A TCP listener on the hotspot that switches itself off (the ESP32 bridge and inbox)."""

import asyncio
import logging
from datetime import UTC, datetime, timedelta

log = logging.getLogger(__name__)


class TimedListener:
    name = "listener"  # in the log

    def __init__(self, bind_host: str, bind_port: int) -> None:
        self._bind = (bind_host, bind_port)
        self._server: asyncio.Server | None = None
        self._timer: asyncio.Task[None] | None = None
        self._until: datetime | None = None
        self._lock = asyncio.Lock()

    async def _serve(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        raise NotImplementedError

    def _closing(self) -> None:
        """Called while the server closes, before waiting for it."""

    async def _open(self, minutes: float) -> None:
        """Under self._lock: listen (again); a second open renews the time."""
        await self._stop()
        self._server = await asyncio.start_server(self._serve, *self._bind)
        self._until = datetime.now(UTC) + timedelta(minutes=minutes)
        self._timer = asyncio.create_task(self._expire(minutes * 60))

    async def stop(self) -> None:
        async with self._lock:
            await self._stop()

    async def _stop(self) -> None:
        if self._timer is not None and self._timer is not asyncio.current_task():
            self._timer.cancel()
        self._timer = None
        if self._server is not None:
            self._server.close()
            self._closing()
            await self._server.wait_closed()
            self._server, self._until = None, None
            log.warning("esp32 %s off", self.name)

    async def _expire(self, seconds: float) -> None:
        await asyncio.sleep(seconds)
        await self.stop()

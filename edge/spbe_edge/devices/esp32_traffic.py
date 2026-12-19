"""What passes between the PC and the ESP32 relay board, for the Palang tab (Abel 2026-12-19: see
what Vicki's firmware sends). Out: each command the edge sends and the board's answer (a status poll
only when its answer changes). In: while a developer switched the inbox on, anything the board (or
anyone on the hotspot) sends to http://10.42.0.1:8038/, kept raw. In memory only, the last
MAX_ENTRIES; an edge restart clears it and closes the inbox."""

import asyncio
import hmac
import logging
from collections import deque
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Literal

from spbe_edge.devices.timed_listener import TimedListener

log = logging.getLogger(__name__)

MAX_ENTRIES = 50
MAX_TEXT = 500  # characters kept of a command, answer or message
BIND_HOST = "10.42.0.1"  # the PC on the tablet hotspot, as esp32_bridge
BIND_PORT = 8038  # opened to the hotspot only (kunci.sh)
MINUTES = 60
READ_TIMEOUT_S = 5.0
MAX_HEAD = 8192  # request line and headers
MAX_BODY = 4096  # read and kept at most; the rest is dropped
REPLY = (
    b"HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\nContent-Length: 3\r\n"
    b"Connection: close\r\n\r\nOK\n"
)


@dataclass(frozen=True)
class Entry:
    ts: datetime  # UTC
    direction: Literal["out", "in"]
    text: str  # out: the command; in: method, path and body
    answer: str | None  # out: the board's answer, or the error; in: None
    ok: bool  # out: answered; in: the X-Key matched (True when no key is set)
    source: str | None = None  # in: the sender's address


def _cut(s: str) -> str:
    return s if len(s) <= MAX_TEXT else s[:MAX_TEXT] + "..."


class Traffic:
    def __init__(self) -> None:
        self._entries: deque[Entry] = deque(maxlen=MAX_ENTRIES)

    def sent(self, command: str, answer: str, ok: bool) -> None:
        now = datetime.now(UTC)
        self._entries.append(Entry(now, "out", _cut(command or "(status)"), _cut(answer), ok))

    def received(self, text: str, source: str, key_ok: bool) -> None:
        self._entries.append(Entry(datetime.now(UTC), "in", _cut(text), None, key_ok, source))

    def entries(self) -> list[Entry]:
        """Newest first."""
        return list(reversed(self._entries))


@dataclass(frozen=True)
class InboxState:
    active: bool
    until: datetime | None  # UTC, when it switches itself off
    url: str  # what the firmware sends to


class Esp32Inbox(TimedListener):
    """A plain HTTP listener on the hotspot: any method and path, answered "OK", recorded."""

    name = "inbox"

    def __init__(self, bind_host: str = BIND_HOST, bind_port: int = BIND_PORT) -> None:
        super().__init__(bind_host, bind_port)
        self._traffic = Traffic()
        self._key: str | None = None

    def state(self) -> InboxState:
        url = f"http://{self._bind[0]}:{self._bind[1]}/"
        return InboxState(self._server is not None, self._until, url)

    async def start(self, traffic: Traffic, key: str | None, minutes: float = MINUTES) -> None:
        """Listen (again) into traffic; a second start renews the time."""
        async with self._lock:
            self._traffic, self._key = traffic, key
            await self._open(minutes)
        log.warning("esp32 inbox on %s:%s", *self._bind)

    async def _serve(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        peer = writer.get_extra_info("peername")
        source = str(peer[0]) if peer else "?"
        try:
            req = await asyncio.wait_for(read_request(reader), READ_TIMEOUT_S)
            key_ok = self._key is None or hmac.compare_digest(req.key or "", self._key)
            self._traffic.received(req.text(), source, key_ok)
            writer.write(REPLY)
            await writer.drain()
        except (
            TimeoutError,
            ValueError,
            ConnectionError,
            asyncio.IncompleteReadError,
            asyncio.LimitOverrunError,
        ) as e:
            self._traffic.received(f"(tidak terbaca: {type(e).__name__})", source, False)
        finally:
            writer.close()


@dataclass(frozen=True)
class Request:
    method: str
    path: str
    body: str  # at most MAX_BODY bytes, as UTF-8
    key: str | None  # its X-Key header

    def text(self) -> str:
        """'METHOD /path body', as the Palang tab shows it."""
        return f"{self.method} {self.path}" + (f" {self.body}" if self.body else "")


async def read_request(reader: asyncio.StreamReader) -> Request:
    """One HTTP request off the hotspot; ValueError if it is not one."""
    head = await reader.readuntil(b"\r\n\r\n")
    if len(head) > MAX_HEAD:
        raise ValueError("head too long")
    lines = head.decode("latin-1").split("\r\n")
    parts = lines[0].split(" ")
    if len(parts) != 3:  # noqa: PLR2004 - METHOD PATH VERSION
        raise ValueError("not an HTTP request line")
    headers = {
        k.strip().lower(): v.strip() for k, _, v in (ln.partition(":") for ln in lines[1:] if ln)
    }
    length = min(int(headers.get("content-length", "0") or 0), MAX_BODY)
    body = (await reader.readexactly(length)).decode("utf-8", "replace") if length > 0 else ""
    return Request(parts[0], parts[1], body, headers.get("x-key"))

"""ESP32 relay board on the gate WiFi (Vicki's firmware): `POST /cmd` with the form field
`c=<command>` answers the four relays as 4 characters, relay 1 first, `1` on and `0` off. The
barrier opens with `pulse <n> <ms>`: the ESP32 times the pulse itself, so a WiFi drop halfway
never leaves the relay on. Loop detectors wired to the board (`loops` in the config) are read with
`GET /loop`, one character per loop (`1` occupied), at most every POLL_S; the board also pushes each
change to `POST /api/devices/loop` (api/devices.py), applied at once. A board with no loops keeps
the tablet's arrive/leave as the loop. A key, when its env var is set, goes in the X-Key header."""

import asyncio
import hmac
import re
import time
from collections.abc import Callable

import httpx

RELAYS = re.compile(r"[01]{4}")
LOOPS = re.compile(r"[01]{1,8}")
PULSE_MS = (50, 10000)  # the firmware's range
POLL_S = 5.0
TIMEOUT_S = 3.0


class Esp32HttpRelay:
    def __init__(
        self,
        host: str,
        port: int,
        key: str | None = None,
        loops: int = 0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.host, self.port = host, port
        self._key = key
        self.loops = loops  # loop detectors wired to the board; 0: none
        self._clock = clock
        self.ok = False  # the last request was answered: /api/health shows it
        self.relays: str | None = None  # the board's last answer, e.g. "1000"
        self._loop_state: str | None = None  # the last known loops, e.g. "10"
        self._loop_at = float("-inf")  # when GET /loop last answered
        self._event_at = float("-inf")  # when the board last pushed a change
        self._lock = asyncio.Lock()

    async def pulse(self, coil: int, ms: int) -> None:
        lo, hi = PULSE_MS
        if not lo <= ms <= hi:
            raise ValueError(f"esp32 pulse {ms} ms: must be {lo}..{hi}")
        await self._cmd(f"pulse {self._ch(coil)} {ms}")

    async def set_coil(self, coil: int, on: bool) -> None:
        await self._cmd(f"{'on' if on else 'off'} {self._ch(coil)}")

    async def read_input(self, idx: int) -> bool:
        """Loop `idx` (1 first) as last known, asked again once older than POLL_S; raises when
        the board does not answer, so the lane counts the loop as unreadable (no close)."""
        self._loop_no(idx)
        if self._clock() - self._loop_at >= POLL_S:
            await self._read_loops()
        assert self._loop_state is not None
        return self._loop_state[idx - 1] == "1"

    def loop_event(self, idx: int, detected: bool) -> None:
        """A change the board pushed; before the first GET /loop there is nothing to update."""
        self._loop_no(idx)
        if self._loop_state is None:
            return
        bits = list(self._loop_state)
        bits[idx - 1] = "1" if detected else "0"
        self._loop_state, self._event_at = "".join(bits), self._clock()

    def accepts(self, key: str) -> bool:
        """The pushed X-Key is this board's; a board with no key accepts no push."""
        return self._key is not None and hmac.compare_digest(self._key.encode(), key.encode())

    async def status(self) -> str | None:
        """Ask the board its relays (empty command); None when it does not answer."""
        try:
            return await self._cmd("")
        except (httpx.HTTPError, ValueError):
            return None

    async def watch(self) -> None:
        """Keep ok fresh for /api/health while no barrier opens, until cancelled."""
        while True:
            await self.status()
            await asyncio.sleep(POLL_S)

    def close(self) -> None:
        pass  # a client per request: nothing held open

    @staticmethod
    def _ch(coil: int) -> int:
        if not 1 <= coil <= 4:
            raise ValueError(f"esp32 relay {coil}: must be 1..4, as printed on the board")
        return coil

    def _loop_no(self, idx: int) -> None:
        if not 1 <= idx <= self.loops:
            raise ValueError(f"esp32 loop {idx}: the board has {self.loops} loop(s)")

    async def _read_loops(self) -> None:
        asked = self._clock()
        body = await self._request("GET", "/loop")
        if not LOOPS.fullmatch(body) or len(body) < self.loops:
            self.ok = False
            raise ValueError(f"esp32 answered {body[:40]!r}, not {self.loops} loop states")
        if self._loop_state is None or asked >= self._event_at:  # a push while asking is newer
            self._loop_state = body
        self._loop_at = asked

    async def _cmd(self, c: str) -> str:
        body = await self._request("POST", "/cmd", {"c": c})
        if not RELAYS.fullmatch(body):
            self.ok = False
            raise ValueError(f"esp32 answered {body[:40]!r}, not 4 relay states")
        self.relays = body
        return body

    async def _request(self, method: str, path: str, data: dict[str, str] | None = None) -> str:
        headers = {"X-Key": self._key} if self._key else {}
        url = f"http://{self.host}:{self.port}{path}"
        try:
            async with self._lock, httpx.AsyncClient(timeout=TIMEOUT_S) as http:
                r = await http.request(method, url, data=data, headers=headers)
            r.raise_for_status()
        except Exception:
            self.ok = False
            raise
        self.ok = True
        return r.text.strip()

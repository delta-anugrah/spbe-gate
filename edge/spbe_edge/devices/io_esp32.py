"""ESP32 relay board on the gate WiFi (Vicki's firmware): `POST /cmd` with the form field
`c=<command>` answers the four relays as 4 characters, relay 1 first, `1` on and `0` off. The
barrier opens with `pulse <n> <ms>`: the ESP32 times the pulse itself, so a WiFi drop halfway
never leaves the relay on. Loop detectors wired to the board (`loops` in the config) are read with
`GET /loop`, one character per loop (`1` occupied), at most every POLL_S for the lanes' watch
(POLL_OCCUPIED_S while one is occupied) and afresh before and while a barrier lowers
(read_input_now); the board also pushes each change to the PC's loop door (devices/esp32_loop.py),
applied at once. A command cuts a poll in flight, which then asks again behind it. A board that
stops answering is asked by itself less and less often (BACKOFF_MAX_S); a command or a barrier
close still asks it at once. A board with no loops keeps the tablet's arrive/leave as the loop. A
key, when its env var is set, goes in the X-Key header."""

import asyncio
import hmac
import re
import time
from collections.abc import Callable

import httpx

from spbe_edge.devices.esp32_traffic import Traffic

RELAYS = re.compile(r"[01]{4}")
MAX_LOOPS = 8  # characters the firmware's GET /loop may answer
PULSE_MS = (50, 10000)  # the firmware's range
POLL_S = 5.0
POLL_OCCUPIED_S = 1.0  # a lost push "clear" must not make a person's second a truck's three
BACKOFF_MAX_S = 60.0  # a board that stopped answering is asked by itself at most this rarely
TIMEOUT_S = 3.0
LOOP_LABEL = "GET /loop"  # how a loop read shows on the Palang tab's traffic


class BoardDown(ConnectionError):
    """The board did not answer lately: not asked again by itself before its back-off ends."""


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
        self.key = key  # also checks what the board pushes (esp32_loop, esp32_traffic's inbox)
        self.loops = loops  # loop detectors wired to the board; 0: none
        self._clock = clock
        self.ok = False  # the last request was answered: /api/health shows it
        self.relays: str | None = None  # the board's last answer, e.g. "1000"
        self.traffic = Traffic()  # the Palang tab's log of commands and answers
        self._loops_re = re.compile(rf"[01]{{{max(loops, 1)},{MAX_LOOPS}}}")
        self._loop_state: str | None = None  # the last known loops, e.g. "10"
        self._loop_at = float("-inf")  # when GET /loop last answered
        self._event_at = float("-inf")  # when the board last pushed a change
        self._pushed: dict[int, float] = {}  # loop -> when the board last pushed it
        self._retry_at = float("-inf")  # down: when a poll may ask it again
        self._backoff = POLL_S
        self._lock = asyncio.Lock()
        self._polling: asyncio.Task[httpx.Response] | None = None  # the poll in flight
        self._loop_lock = asyncio.Lock()  # two lanes on one loop ask the board once per POLL_S

    async def pulse(self, coil: int, ms: int) -> None:
        lo, hi = PULSE_MS
        if not lo <= ms <= hi:
            raise ValueError(f"esp32 pulse {ms} ms: must be {lo}..{hi}")
        await self._cmd(f"pulse {self._ch(coil)} {ms}")

    async def set_coil(self, coil: int, on: bool) -> None:
        await self._cmd(f"{'on' if on else 'off'} {self._ch(coil)}")

    async def read_input(self, idx: int) -> bool:
        """Loop `idx` (1 first) as last known, asked again once old; raises when the board does
        not answer, or is backing off after it did not, so the lane counts the loop as
        unreadable (no close)."""
        self._loop_no(idx)
        if not self._known(idx):  # looked at first: a push counts while another read hangs
            async with self._loop_lock:
                if not self._known(idx):
                    if self._clock() < self._retry_at:
                        raise BoardDown(f"esp32 {self.host}: no answer, asked again in a while")
                    await self._read_loops()
        assert self._loop_state is not None
        return self._loop_state[idx - 1] == "1"

    async def read_input_now(self, idx: int) -> bool:
        """Loop `idx` asked now, past the cache and any back-off: a barrier lowers only on what
        the board says this moment (devices/io.py)."""
        self._loop_no(idx)
        async with self._loop_lock:
            await self._read_loops()
        assert self._loop_state is not None
        return self._loop_state[idx - 1] == "1"

    def _known(self, idx: int) -> bool:
        if self._loop_state is None:
            return False
        every = POLL_OCCUPIED_S if "1" in self._loop_state else POLL_S
        at = max(self._loop_at, self._pushed.get(idx, float("-inf")))
        return self._clock() - at < every

    def loop_event(self, idx: int, detected: bool) -> None:
        """A change the board pushed; before the first GET /loop there is nothing to update. The
        board is up again: the next poll asks it at once."""
        self._loop_no(idx)
        self._retry_at, self._backoff = float("-inf"), POLL_S
        if self._loop_state is None:
            return
        bits = list(self._loop_state)
        bits[idx - 1] = "1" if detected else "0"
        self._loop_state, self._event_at = "".join(bits), self._clock()
        if self.ok:  # after an outage a push may have been lost: the next read asks the board
            self._pushed[idx] = self._event_at

    def accepts(self, key: str) -> bool:
        """The pushed X-Key is this board's; a board with no key accepts no push."""
        return self.key is not None and hmac.compare_digest(self.key.encode(), key.encode())

    async def status(self) -> str | None:
        """Ask the board its relays (empty command); None when it does not answer."""
        try:
            return await self._cmd("")
        except (httpx.HTTPError, ValueError):
            return None

    async def watch(self) -> None:
        """Keep ok fresh for /api/health while no barrier opens, until cancelled; a board that
        stopped answering is asked as its back-off allows."""
        while True:
            if self._clock() >= self._retry_at:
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
        body = await self._call("GET", "/loop", None, self._loops_re, LOOP_LABEL, self._loop_state)
        if self._loop_state is None or asked >= self._event_at:  # a push while asking is newer
            self._loop_state = body
        self._loop_at = asked

    async def _cmd(self, c: str) -> str:
        self.relays = await self._call("POST", "/cmd", {"c": c}, RELAYS, c, self.relays)
        return self.relays

    async def _call(
        self,
        method: str,
        path: str,
        data: dict[str, str] | None,
        answer: re.Pattern[str],
        label: str,
        last: str | None,
    ) -> str:
        """One request, its answer matching `answer`. The Palang tab sees every command (`label`
        not empty and not LOOP_LABEL); a poll only when its answer changed or it failed first."""
        poll = not label or label == LOOP_LABEL
        was_ok = self.ok
        if not poll and self._polling is not None:
            self._polling.cancel()
        try:
            r = await self._ask(method, path, data, poll)
            r.raise_for_status()
            body = r.text.strip()
            if not answer.fullmatch(body):
                raise ValueError(f"esp32 answered {body[:40]!r}, not {answer.pattern}")
        except Exception as e:
            if not poll or was_ok:  # a failing poll once, not every POLL_S
                self.traffic.sent(label, f"{type(e).__name__}: {e}", ok=False)
            self._down()
            raise
        if not poll or body != last or not was_ok:
            self.traffic.sent(label, body, ok=True)
        self.ok, self._retry_at, self._backoff = True, float("-inf"), POLL_S
        return body

    async def _ask(
        self, method: str, path: str, data: dict[str, str] | None, poll: bool
    ) -> httpx.Response:
        """One request at a time; a poll that a command cut waits its turn behind it."""
        headers = {"X-Key": self.key} if self.key else {}
        url = f"http://{self.host}:{self.port}{path}"

        async def send() -> httpx.Response:
            async with httpx.AsyncClient(timeout=TIMEOUT_S) as http:
                return await http.request(method, url, data=data, headers=headers)

        while True:
            async with self._lock:
                if not poll:
                    return await send()
                self._polling = sending = asyncio.create_task(send())
                try:
                    await asyncio.wait({sending})
                finally:
                    sending.cancel()  # this read itself was cancelled: nobody waits for it
                    self._polling = None
            if not sending.cancelled():
                return sending.result()

    def _down(self) -> None:
        """Not answered: polls wait POLL_S, then twice as long each time, up to BACKOFF_MAX_S."""
        self.ok = False
        self._retry_at = self._clock() + self._backoff
        self._backoff = min(self._backoff * 2, BACKOFF_MAX_S)

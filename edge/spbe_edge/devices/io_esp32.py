"""ESP32 relay board on the gate WiFi (Vicki's firmware): `POST /cmd` with the form field
`c=<command>` answers the four relays as 4 characters, relay 1 first, `1` on and `0` off. The
barrier opens with `pulse <n> <ms>`: the ESP32 times the pulse itself, so a WiFi drop halfway
never leaves the relay on. The board has no inputs, so a lane on it has no loop (the tablet's
arrive/leave stay the loop, as with usb_hid). A key, when its env var is set, goes in the X-Key
header."""

import asyncio
import re

import httpx

RELAYS = re.compile(r"[01]{4}")
PULSE_MS = (50, 10000)  # the firmware's range
POLL_S = 5.0
TIMEOUT_S = 3.0


class Esp32HttpRelay:
    def __init__(self, host: str, port: int, key: str | None = None) -> None:
        self.host, self.port = host, port
        self._key = key
        self.ok = False  # the last request was answered: /api/health shows it
        self.relays: str | None = None  # the board's last answer, e.g. "1000"
        self._lock = asyncio.Lock()

    async def pulse(self, coil: int, ms: int) -> None:
        lo, hi = PULSE_MS
        if not lo <= ms <= hi:
            raise ValueError(f"esp32 pulse {ms} ms: must be {lo}..{hi}")
        await self._cmd(f"pulse {self._ch(coil)} {ms}")

    async def set_coil(self, coil: int, on: bool) -> None:
        await self._cmd(f"{'on' if on else 'off'} {self._ch(coil)}")

    async def read_input(self, idx: int) -> bool:
        raise NotImplementedError("the ESP32 relay board has no inputs")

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

    async def _cmd(self, c: str) -> str:
        headers = {"X-Key": self._key} if self._key else {}
        url = f"http://{self.host}:{self.port}/cmd"
        try:
            async with self._lock, httpx.AsyncClient(timeout=TIMEOUT_S) as http:
                r = await http.post(url, data={"c": c}, headers=headers)
            r.raise_for_status()
            body = r.text.strip()
            if not RELAYS.fullmatch(body):
                raise ValueError(f"esp32 answered {body[:40]!r}, not 4 relay states")
        except Exception:
            self.ok = False
            raise
        self.ok, self.relays = True, body
        return body

"""The ESP32 board's loop door: the PC listens on the tablet hotspot (BIND_HOST:BIND_PORT, opened
to the hotspot only by kunci.sh) for `POST /api/devices/loop {"loop": n, "detected": bool}` with
the board's own X-Key, and applies the change at once (io_esp32.Esp32HttpRelay.loop_event). The web
app (127.0.0.1:8010) stays off the hotspot's reach, so the firmware's event URL is
http://10.42.0.1:8039/api/devices/loop. A lost or repeated push is harmless: the lanes' GET /loop
every POLL_S stays the source of truth. Every push shows on the Palang tab's traffic."""

import argparse
import asyncio
import contextlib
import json
import logging
import os
from collections.abc import Iterable
from datetime import UTC, datetime

import httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from spbe_edge.devices.esp32_traffic import BIND_HOST, READ_TIMEOUT_S, read_request
from spbe_edge.devices.io_esp32 import MAX_LOOPS, Esp32HttpRelay

log = logging.getLogger(__name__)

BIND_PORT = 8039  # opened to the hotspot only (kunci.sh)
PATH = "/api/devices/loop"
RETRY_S = 10.0  # the hotspot's address may come up after the edge
_REASONS = {204: "No Content", 400: "Bad Request", 401: "Unauthorized", 404: "Not Found"}


class LoopEvent(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    loop: int = Field(ge=1, le=MAX_LOOPS)
    detected: bool


def apply(boards: Iterable[Esp32HttpRelay], key: str | None, body: str) -> tuple[int, str]:
    """A push's answer: 204, 401 BAD_KEY (no key, a wrong one, or a board with none), 400
    BAD_BODY or UNKNOWN_LOOP (a loop the board has not got)."""
    # shortcut: boards sharing a key all take the push; give each its own key for two boards
    mine = [b for b in boards if key is not None and b.accepts(key)]
    if not mine:
        return 401, "BAD_KEY"
    try:
        event = LoopEvent.model_validate(json.loads(body))
    except (ValueError, ValidationError):
        return 400, "BAD_BODY"
    wired = [b for b in mine if event.loop <= b.loops]
    if not wired:
        return 400, "UNKNOWN_LOOP"
    for board in wired:
        board.loop_event(event.loop, event.detected)
    return 204, ""


def _reply(status: int, reason: str) -> bytes:
    body = json.dumps({"reason": reason}).encode() if reason else b""
    head = f"HTTP/1.1 {status} {_REASONS[status]}\r\nConnection: close\r\n"
    if body:
        head += "Content-Type: application/json\r\n"
    return f"{head}Content-Length: {len(body)}\r\n\r\n".encode() + body


class Esp32LoopDoor:
    def __init__(
        self,
        boards: list[Esp32HttpRelay],
        bind_host: str = BIND_HOST,
        bind_port: int = BIND_PORT,
    ) -> None:
        self._boards = boards
        self._bind = (bind_host, bind_port)
        self._server: asyncio.Server | None = None
        self.ready = asyncio.Event()  # set while listening

    async def run(self) -> None:
        """Listen until cancelled; until the hotspot's address exists, try again every RETRY_S."""
        told = False
        while True:
            try:
                server = await asyncio.start_server(self._serve, *self._bind)
            except OSError:
                if not told:
                    log.warning("esp32 loop door: cannot listen on %s:%s yet", *self._bind)
                    told = True
                await asyncio.sleep(RETRY_S)
                continue
            log.info("esp32 loop door on %s:%s", *self._bind)
            self._server = server
            self.ready.set()
            try:
                async with server:
                    await server.serve_forever()
            finally:
                self._server = None
                self.ready.clear()

    async def _serve(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        peer = writer.get_extra_info("peername")
        source = str(peer[0]) if peer else "?"
        try:
            req = await asyncio.wait_for(read_request(reader), READ_TIMEOUT_S)
        except (
            TimeoutError,
            ValueError,
            ConnectionError,
            asyncio.IncompleteReadError,
            asyncio.LimitOverrunError,
        ):
            writer.close()
            return
        if (req.method, req.path) != ("POST", PATH):
            status, reason = 404, "NOT_FOUND"
        else:
            status, reason = apply(self._boards, req.key, req.body)
        for board in self._boards:  # what the board sent, on the Palang tab
            board.traffic.received(req.text(), source, status != 401)
        if status != 204:
            log.warning(
                "esp32 loop door: %s from %s answered %s %s", req.path, source, status, reason
            )
        try:
            writer.write(_reply(status, reason))
            await writer.drain()
        except ConnectionError:
            pass
        finally:
            writer.close()


async def _try(host: str, port: int, key: str, loops: int, listen: str) -> None:
    """Vicki's bench test with no PC SPBE: the same door on a laptop, the board's loops printed."""
    board = Esp32HttpRelay(host, port, key, loops)
    door = Esp32LoopDoor([board], listen, BIND_PORT)
    task = asyncio.create_task(door.run())
    print(f"Pintu loop di http://<IP laptop>:{BIND_PORT}{PATH}, ESP32 {host}:{port}; Ctrl+C keluar")
    last, shown = None, datetime.min.replace(tzinfo=UTC)
    try:
        while True:
            try:
                await board.read_input_now(1)
                now = "".join([str(int(await board.read_input(i + 1))) for i in range(loops)])
            except (OSError, ValueError, httpx.HTTPError) as err:
                now = f"tidak terbaca ({type(err).__name__})"
            if now != last:
                print(f"GET /loop: {now}")
                last = now
            pushed = [x for x in board.traffic.entries() if x.direction == "in" and x.ts > shown]
            for x in reversed(pushed):
                print(f"kiriman dari {x.source}: {x.text} (kunci {'cocok' if x.ok else 'SALAH'})")
            shown = pushed[0].ts if pushed else shown
            await asyncio.sleep(1)
    finally:
        task.cancel()


def main() -> None:
    p = argparse.ArgumentParser(description="Uji loop ESP32 tanpa PC SPBE (pintu loop di laptop)")
    p.add_argument("--esp32", required=True, help="alamat ESP32, misal 192.168.18.31")
    p.add_argument("--port", type=int, default=80)
    p.add_argument("--loops", type=int, default=2)
    p.add_argument("--listen", default="0.0.0.0", help="alamat laptop yang didengarkan")  # noqa: S104
    key = os.environ.get("SPBE_RELAY_KEY")
    if not key:
        raise SystemExit("Isi SPBE_RELAY_KEY dulu (kunci yang sama dengan firmware).")
    a = p.parse_args()
    with contextlib.suppress(KeyboardInterrupt):
        asyncio.run(_try(a.esp32, a.port, key, a.loops, a.listen))


if __name__ == "__main__":
    main()

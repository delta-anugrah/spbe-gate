"""A fake ESP32 relay board with loops, for trying the edge without Vicki's board (dev only): it
answers `POST /cmd` (`c=pulse <n> <ms>`, `on|off <n>`, empty: status) with its four relays and
`GET /loop` with its loops, checks X-Key when given one, and pushes each loop change to the PC's
loop door like the firmware does. Typed on stdin while it runs: `1` or `2` toggles that loop,
`down` / `up` stops and resumes answering (WiFi lost), `q` quits.

    python -m spbe_edge.sim.esp32 --port 8090 --key rahasia \\
        --push http://127.0.0.1:8039/api/devices/loop
"""

import argparse
import asyncio
import json
import sys
from urllib.parse import parse_qs

import httpx

from spbe_edge.devices.esp32_traffic import read_request


class FakeBoard:
    def __init__(self, loops: int = 2, key: str | None = None, push: str | None = None) -> None:
        self.relays, self.loops = ["0"] * 4, ["0"] * loops
        self.key, self.push_url = key, push
        self.up = True  # False: no answer, as off the WiFi
        self.seen: list[str] = []  # each request as "METHOD /path c=..."

    async def serve(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            req = await read_request(reader)
            self.seen.append(req.text())
            if not self.up:
                return  # dropped: the edge times out
            if self.key is not None and req.key != self.key:
                status, body = "401 Unauthorized", "bad key"
            elif (req.method, req.path) == ("GET", "/loop"):
                status, body = "200 OK", "".join(self.loops)
            elif (req.method, req.path) == ("POST", "/cmd"):
                status, body = "200 OK", self._cmd(parse_qs(req.body).get("c", [""])[0])
            else:
                status, body = "404 Not Found", "not found"
            writer.write(
                f"HTTP/1.1 {status}\r\nContent-Length: {len(body)}\r\nConnection: close\r\n\r\n"
                f"{body}".encode()
            )
            await writer.drain()
        finally:
            writer.close()

    def _cmd(self, c: str) -> str:
        parts = c.split()
        if parts and parts[0] in ("pulse", "on", "off") and len(parts) > 1:
            n = int(parts[1]) - 1
            self.relays[n] = "1" if parts[0] == "on" else "0"  # a pulse ends before it answers here
        return "".join(self.relays)

    async def set_loop(self, n: int, detected: bool) -> int | None:
        """Loop `n` (1 first) changes; pushed to the door, its HTTP status returned (None: none)."""
        self.loops[n - 1] = "1" if detected else "0"
        if not self.push_url:
            return None
        headers = {"X-Key": self.key} if self.key else {}
        body = json.dumps({"loop": n, "detected": detected})
        try:
            async with httpx.AsyncClient(timeout=3) as http:
                r = await http.post(self.push_url, content=body, headers=headers)
        except httpx.HTTPError as e:
            print(f"push gagal: {type(e).__name__}", file=sys.stderr)
            return None
        return r.status_code


async def _main(args: argparse.Namespace) -> None:
    board = FakeBoard(args.loops, args.key, args.push)
    server = await asyncio.start_server(board.serve, args.host, args.port)
    print(f"ESP32 palsu di http://{args.host}:{args.port}  (1/2 loop, down/up, q keluar)")
    loop = asyncio.get_running_loop()
    async with server:
        while (line := (await loop.run_in_executor(None, sys.stdin.readline)).strip()) != "q":
            if line.isdigit() and 1 <= int(line) <= args.loops:
                n = int(line)
                status = await board.set_loop(n, board.loops[n - 1] == "0")
                print(f"loop {''.join(board.loops)}, push {status}")
            elif line in ("down", "up"):
                board.up = line == "up"
                print("menjawab" if board.up else "diam (WiFi putus)")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8090)
    p.add_argument("--loops", type=int, default=2)
    p.add_argument("--key")
    p.add_argument(
        "--push", help="the loop door's URL, e.g. http://127.0.0.1:8039/api/devices/loop"
    )
    asyncio.run(_main(p.parse_args()))


if __name__ == "__main__":
    main()

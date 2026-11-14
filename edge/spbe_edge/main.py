"""`spbe-edge`: run the edge service. Binds 127.0.0.1 only, until PIN/JWT login lands (M4).

Two loopback servers in one process: the edge API (--port), agen-lokasi's hand-off (serah.port)."""

import argparse
import asyncio
import signal
from collections.abc import Iterator
from contextlib import contextmanager
from types import FrameType

import uvicorn

from spbe_edge.api.app import create_app_from_env
from spbe_edge.serah import create_serah_app

HOST = "127.0.0.1"


class _Server(uvicorn.Server):
    """A uvicorn server that leaves signals to `_serve`: with two servers, each would replace the
    other's handler, and the one that ends first would re-raise the signal into the loop."""

    @contextmanager
    def capture_signals(self) -> Iterator[None]:
        yield


async def _serve(port: int) -> None:
    app = create_app_from_env()
    services = app.state.services
    serah_app = create_serah_app(services.sessions, services.cfg.serah.token_file)
    await _run(
        [
            _Server(uvicorn.Config(app, host=HOST, port=port)),
            _Server(uvicorn.Config(serah_app, host=HOST, port=services.cfg.serah.port)),
        ]
    )


async def _run(servers: list[_Server]) -> None:
    def stop(_sig: int, _frame: FrameType | None) -> None:
        for server in servers:
            server.should_exit = True

    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, stop)
    await asyncio.gather(*(server.serve() for server in servers))


def serve(port: int) -> None:
    asyncio.run(_serve(port))


def main() -> None:
    parser = argparse.ArgumentParser(prog="spbe-edge", description=__doc__)
    parser.add_argument("--port", type=int, default=8000)
    serve(parser.parse_args().port)

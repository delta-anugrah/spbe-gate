"""`spbe-edge`: run the edge service. Binds 127.0.0.1 only, until PIN/JWT login lands (M4).

Two loopback servers in one process: the edge API (--port), agen-lokasi's hand-off (serah.port)."""

import argparse
import asyncio
import logging
import signal
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from types import FrameType

import uvicorn

from spbe_edge.api.app import create_app_from_env
from spbe_edge.serah import create_serah_app

HOST = "127.0.0.1"
GRACE_S = 10  # seconds before open connections are cut at a stop


class _Server(uvicorn.Server):
    """A uvicorn server that leaves signals to `_serve`: with two servers, each would replace the
    other's handler, and the one that ends first would re-raise the signal into the loop."""

    @contextmanager
    def capture_signals(self) -> Iterator[None]:
        yield


async def _serve(port: int) -> None:
    app = create_app_from_env()
    services = app.state.services
    cfg = services.cfg
    serah_app = create_serah_app(services.sessions, cfg.serah.token_file, cfg.evidence)
    serah_port = services.cfg.serah.port
    if serah_port == port:
        raise SystemExit(f"serah.port {serah_port} is the edge's own --port; give them two ports")
    await _run(
        [
            _Server(uvicorn.Config(app, host=HOST, port=port, timeout_graceful_shutdown=GRACE_S)),
            _Server(
                uvicorn.Config(
                    serah_app, host=HOST, port=serah_port, timeout_graceful_shutdown=GRACE_S
                )
            ),
        ]
    )


def _stopper(servers: list[_Server]) -> Callable[[int, FrameType | None], None]:
    """The signal handler: the first signal stops both servers, a second SIGINT forces them."""

    def stop(sig: int, _frame: FrameType | None) -> None:
        for server in servers:
            if server.should_exit and sig == signal.SIGINT:
                server.force_exit = True  # an open MJPEG stream can hold a graceful stop forever
            server.should_exit = True

    return stop


async def _run(servers: list[_Server]) -> None:
    stop = _stopper(servers)
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, stop)
    await asyncio.gather(*(server.serve() for server in servers))


def serve(port: int) -> None:
    asyncio.run(_serve(port))


def main() -> None:
    parser = argparse.ArgumentParser(prog="spbe-edge", description=__doc__)
    parser.add_argument("--port", type=int, default=8000)
    # the app's INFO lines (claude plate reads, lane steps) reach journalctl
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    serve(parser.parse_args().port)


if __name__ == "__main__":  # `python -m spbe_edge.main` used to exit 0 without serving
    main()

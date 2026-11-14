"""`spbe-edge` runner: one stop handler for both servers, and two distinct ports."""

import signal
from pathlib import Path
from types import SimpleNamespace

import pytest
import uvicorn
from fastapi import FastAPI

from spbe_edge import main as edge_main
from spbe_edge.config import load_config
from spbe_edge.main import _Server, _stopper


def _servers() -> list[_Server]:
    return [_Server(uvicorn.Config(FastAPI())) for _ in range(2)]


def test_first_signal_stops_both_second_sigint_forces() -> None:
    servers = _servers()
    stop = _stopper(servers)

    stop(signal.SIGINT, None)
    assert all(s.should_exit and not s.force_exit for s in servers)

    stop(signal.SIGINT, None)
    assert all(s.force_exit for s in servers)


def test_second_sigterm_does_not_force() -> None:
    servers = _servers()
    stop = _stopper(servers)

    stop(signal.SIGTERM, None)
    stop(signal.SIGTERM, None)

    assert all(s.should_exit and not s.force_exit for s in servers)


async def test_serah_port_must_differ_from_the_edge_port(monkeypatch: pytest.MonkeyPatch) -> None:
    cfg = load_config(Path(__file__).parents[1] / "config.example.yaml")
    app = FastAPI()
    app.state.services = SimpleNamespace(cfg=cfg, sessions=None)
    monkeypatch.setattr(edge_main, "create_app_from_env", lambda: app)

    with pytest.raises(SystemExit, match="two ports"):
        await edge_main._serve(cfg.serah.port)

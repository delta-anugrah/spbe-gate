"""Continuous recording of the ANPR cameras: ffmpeg per camera with the password only in a file,
restarted when the page changes the camera, and the oldest files deleted past max_gb."""

import asyncio
import base64
import os
import shutil
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from spbe_edge import recording
from spbe_edge.config import RecordingConfig
from spbe_edge.recording import Recorder, playlist, prune, redact
from spbe_edge.recording_clips import Motion

URL = "rtsp://admin:p%40ss@10.0.0.5:554/Streaming/Channels/101"


def _file(folder: Path, name: str, size: int, mtime: float) -> Path:
    f = folder / name
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_bytes(b"x" * size)
    os.utime(f, (mtime, mtime))
    return f


def test_the_oldest_files_go_until_the_folder_fits(tmp_path: Path) -> None:
    old = _file(tmp_path, "ANPR-001/a.mp4", 400, 100)
    older = _file(tmp_path, "ANPR-002/b.mp4", 400, 50)
    new = _file(tmp_path, "ANPR-001/c.mp4", 400, 200)

    assert prune(tmp_path, 900, 0) == [older]
    assert prune(tmp_path, 900, 0) == []
    assert prune(tmp_path, 400, 0) == [old]
    assert new.exists()


def test_a_full_disk_drops_the_oldest_files_below_the_size_limit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    old = _file(tmp_path, "ANPR-001/a.mp4", 400, 100)
    new = _file(tmp_path, "ANPR-001/b.mp4", 400, 200)
    monkeypatch.setattr(shutil, "disk_usage", lambda _p: SimpleNamespace(free=100))

    assert prune(tmp_path, 10_000, 450) == [old]  # 100 free + 400 freed
    assert new.exists()


def test_the_password_stays_out_of_the_command_and_the_log() -> None:
    assert playlist(URL) == f"ffconcat version 1.0\nfile '{URL}'\noption rtsp_transport tcp\n"
    assert "file 'rtsp://a'\\''b'" in playlist("rtsp://a'b")
    assert redact(f"Impossible to open '{URL}' (p@ss)", URL) == (
        "Impossible to open 'rtsp://admin:***@10.0.0.5:554/Streaming/Channels/101' (***)"
    )
    assert redact("no password", "rtsp://10.0.0.5/") == "no password"


class _Ffmpeg:
    """Runs until terminated, as a recording ffmpeg does."""

    def __init__(self, args: tuple[str, ...]) -> None:
        self.args = args
        self.returncode: int | None = None
        self.script_path = Path(args[args.index("-i") + 1])
        self.script = self.script_path.read_text()
        self.stopped = asyncio.Event()

    async def communicate(self) -> tuple[bytes, bytes]:
        await self.stopped.wait()
        return b"", b""

    def terminate(self) -> None:
        self.returncode = -15
        self.stopped.set()

    async def wait(self) -> int:
        return -15


async def test_each_camera_records_and_a_changed_one_restarts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(recording, "CHECK_S", 0.01)
    started: list[_Ffmpeg] = []
    spawned = asyncio.Event()

    async def spawn(*args: str, **_kw: Any) -> _Ffmpeg:
        started.append(_Ffmpeg(args))
        spawned.set()
        return started[-1]

    cams = {"ANPR-001": URL}
    channels: list[int] = []

    def urls(channel: int) -> dict[str, str]:
        channels.append(channel)
        return dict(cams)

    cfg = RecordingConfig(dir=str(tmp_path), stream="sub", mode="terus")
    task = asyncio.create_task(Recorder(cfg, urls, spawn).run())  # type: ignore[arg-type]
    await asyncio.wait_for(spawned.wait(), 5)

    first = started[0]
    assert channels[0] == 102
    assert URL in first.script and not any("p%40ss" in a for a in first.args)
    assert first.args[-1] == str(tmp_path / "ANPR-001" / "%Y%m%dT%H%M%SZ.mp4")

    spawned.clear()
    cams["ANPR-001"] = URL.replace("10.0.0.5", "10.0.0.6")
    await asyncio.wait_for(spawned.wait(), 5)
    assert first.returncode == -15 and "10.0.0.6" in started[1].script
    assert not first.script_path.exists()  # the password's file goes with its ffmpeg

    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert started[1].returncode == -15


async def test_no_folder_records_nothing() -> None:
    def urls(_channel: int) -> dict[str, str]:
        raise AssertionError("not asked")

    await Recorder(RecordingConfig(), urls).run()


class _Captured(Exception):
    pass


async def test_the_service_records_the_cameras_on_the_page(
    db: Any, pg_url: str, face_key: bytes, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from test_anpr_cameras import add_camera

    await add_camera(db, face_key)
    seen: list[dict[str, str]] = []

    class _Recorder:
        def __init__(self, cfg: RecordingConfig, urls: Any, **_kw: Any) -> None:
            self.cfg, self.urls = cfg, urls

        async def run(self) -> None:
            while not (found := self.urls(recording.CHANNEL[self.cfg.stream])):  # noqa: ASYNC110
                await asyncio.sleep(0.01)
            seen.append(found)
            raise _Captured

    monkeypatch.setattr(recording, "Recorder", _Recorder)
    monkeypatch.setattr(recording, "plate_reader", lambda *_a: None)
    monkeypatch.setenv("SPBE_CONFIG", str(Path(__file__).parents[1] / "config.example.yaml"))
    monkeypatch.setenv("SPBE_DB__URL", pg_url)
    monkeypatch.setenv("SPBE_RECORDING__DIR", str(tmp_path))
    monkeypatch.setenv("FACE_TEMPLATE_KEY", base64.b64encode(face_key).decode())

    with pytest.raises(ExceptionGroup):
        await asyncio.wait_for(recording.serve(), 10)

    assert seen == [
        {"ANPR-001": "rtsp://admin:rahasia%401@192.168.1.64:554/Streaming/Channels/101"}
    ]


async def test_mode_gerakan_cuts_clock_pieces_into_tmp_and_watches_the_sub_stream(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    started: list[_Ffmpeg] = []
    spawned = asyncio.Event()
    watched: list[str] = []

    async def spawn(*args: str, **_kw: Any) -> _Ffmpeg:
        started.append(_Ffmpeg(args))
        spawned.set()
        return started[-1]

    def watch(self: Motion, stop: Any) -> None:
        watched.append(self._url)
        stop.wait()

    monkeypatch.setattr(Motion, "watch", watch)
    sub = URL.replace("101", "102")
    cfg = RecordingConfig(dir=str(tmp_path), clip_s=30)
    rec = Recorder(cfg, lambda ch: {"ANPR-001": URL if ch == 101 else sub}, spawn)  # type: ignore[arg-type]
    task = asyncio.create_task(rec.run())
    await asyncio.wait_for(spawned.wait(), 5)
    args = started[0].args
    assert args[-1] == str(tmp_path / "ANPR-001" / "tmp" / "%Y%m%dT%H%M%SZ.mp4")
    assert args[args.index("-segment_time") + 1] == "30" and "-segment_atclocktime" in args
    for _ in range(100):
        if watched:
            break
        await asyncio.sleep(0.01)
    assert watched == [sub]
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert started[0].returncode == -15


async def test_a_clip_stays_only_with_a_plate_read(tmp_path: Path) -> None:
    out, tmp = tmp_path / "ANPR-001", tmp_path / "ANPR-001" / "tmp"
    tmp.mkdir(parents=True)
    plated, empty = tmp / "a.mp4", tmp / "b.mp4"
    plated.write_bytes(b"x")
    empty.write_bytes(b"x")
    reads = {"a.mp4": "D 1234 AB", "b.mp4": None}
    rec = Recorder(RecordingConfig(dir=str(tmp_path)), dict, plates=lambda p: reads[p.name])  # type: ignore[arg-type]

    await rec._keep(plated, out, "ANPR-001")
    await rec._keep(empty, out, "ANPR-001")
    assert (out / "a.mp4").exists() and not plated.exists() and not empty.exists()

    no_models = Recorder(RecordingConfig(dir=str(tmp_path)), dict)  # type: ignore[arg-type]
    empty.write_bytes(b"x")
    await no_models._keep(empty, out, "ANPR-001")
    assert (out / "b.mp4").exists()

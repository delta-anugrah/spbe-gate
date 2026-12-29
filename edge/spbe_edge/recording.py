"""Recording of the lanes' ANPR cameras (Hikvision or Dahua, the Kamera ANPR page): ffmpeg copies
each camera's stream, video only and not re-encoded, into fragmented MP4 files in
recording.dir/<camera code>/, named by their start in UTC. Mode terus keeps every segment_s file;
mode gerakan keeps only the clip_s pieces where something moved and a plate was read
(recording_clips.py). The oldest files go once the folder holds more than max_gb. No dir: nothing
recorded.

Its own service on a PC SPBE (`python -m spbe_edge.recording`, unit spbe-rekam), so a restart of the
edge does not cut the recording; it reads the edge's config and env for the cameras and key."""

import asyncio
import logging
import os
import shutil
import tempfile
import threading
import time
from collections.abc import Awaitable, Callable
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import unquote, urlsplit

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from spbe_edge import event_evidence
from spbe_edge.config import RecordingConfig, load_config
from spbe_edge.devices.anpr_cameras import AnprCameras
from spbe_edge.devices.camera import CameraRegistry
from spbe_edge.recording_clips import Motion, Reader, plate_reader, sweep
from spbe_edge.vision.face.crypto import load_face_key

log = logging.getLogger(__name__)

CHANNEL = {"main": 101, "sub": 102}  # main and sub stream, as anpr_cameras.channel stores them
CHECK_S = 30.0  # how often the camera list and the folder's size are looked at
SWEEP_S = 10.0  # how often mode gerakan looks at its finished pieces
EDGE = Path(__file__).resolve().parents[1]  # the plate models' relative paths start here
RETRY_S = 10.0  # a stopped ffmpeg is started again after this
GB = 1_000_000_000

Spawn = Callable[..., Awaitable[asyncio.subprocess.Process]]


def playlist(url: str) -> str:
    """An ffconcat script naming the camera: ffmpeg reads the url, password included, from this
    file and never from its command line, which `ps` shows to every user."""
    quoted = url.replace("'", "'\\''")
    return f"ffconcat version 1.0\nfile '{quoted}'\noption rtsp_transport tcp\n"


def command(script: Path, out: Path, segment_s: int, at_clock: bool = False) -> list[str]:
    """at_clock: pieces cut on the clock's multiples of segment_s, as mode gerakan expects."""
    return [
        "ffmpeg", "-nostdin", "-loglevel", "error",
        "-f", "concat", "-safe", "0", "-protocol_whitelist", "file,rtsp,rtp,tcp,udp",
        "-i", str(script),
        "-map", "0:v", "-c", "copy",  # the cameras' audio (G.711) does not fit in MP4
        "-f", "segment", "-segment_time", str(segment_s), "-reset_timestamps", "1",
        *(["-segment_atclocktime", "1"] if at_clock else []),
        "-segment_format", "mp4",
        # fragmented: a file cut short by a power loss still plays
        "-segment_format_options", "movflags=+frag_keyframe+empty_moov+default_base_moof",
        "-strftime", "1", str(out / "%Y%m%dT%H%M%SZ.mp4"),
    ]  # fmt: skip


def redact(text: str, url: str) -> str:
    """ffmpeg's errors name the url: its password out, as typed and as decoded."""
    password = urlsplit(url).password
    if not password:
        return text
    return text.replace(password, "***").replace(unquote(password), "***")


def prune(folder: Path, max_bytes: int, min_free: int) -> list[Path]:
    """Delete the oldest recordings until the folder holds at most max_bytes and the disk has
    min_free left for the database; those deleted."""
    files: list[tuple[float, int, Path]] = []
    for f in folder.glob("*/*.mp4"):
        try:
            st = f.stat()
        except OSError:
            continue  # deleted meanwhile
        files.append((st.st_mtime, st.st_size, f))
    files.sort()
    total = sum(size for _, size, _ in files)
    free = shutil.disk_usage(folder).free
    gone = []
    for _, size, f in files:
        if total <= max_bytes and free >= min_free:
            break
        try:
            f.unlink()
        except OSError:
            continue
        total -= size
        free += size
        gone.append(f)
    return gone


@dataclass
class Recorder:
    cfg: RecordingConfig
    urls: Callable[[int], dict[str, str]]  # each camera's stream url by its code, for one channel
    spawn: Spawn = asyncio.create_subprocess_exec
    plates: Reader | None = None  # mode gerakan: a clip's plate; None keeps every clip with motion

    async def run(self) -> None:
        """Record every camera the page lists, following its changes, until cancelled."""
        if not self.cfg.dir:
            return
        folder = Path(self.cfg.dir)
        await asyncio.to_thread(folder.mkdir, parents=True, exist_ok=True)
        running: dict[str, tuple[tuple[str, str], asyncio.Task[None]]] = {}
        try:
            while True:
                wanted = self._wanted()
                for code, (urls, task) in list(running.items()):
                    if wanted.get(code) != urls:
                        task.cancel()
                        del running[code]
                for code, urls in wanted.items():
                    if code not in running:
                        task = asyncio.create_task(self._camera(folder / code, code, *urls))
                        running[code] = (urls, task)
                cfg = self.cfg
                gone = await asyncio.to_thread(
                    prune, folder, int(cfg.max_gb * GB), int(cfg.min_free_gb * GB)
                )
                if gone:
                    log.info("recording: %d oldest files deleted (disk limits)", len(gone))
                await asyncio.sleep(CHECK_S)
        finally:
            for _, task in running.values():
                task.cancel()
            await asyncio.gather(*(t for _, t in running.values()), return_exceptions=True)

    def _wanted(self) -> dict[str, tuple[str, str]]:
        """code -> (recorded stream, motion stream); the motion stream only in mode gerakan."""
        main = self.urls(CHANNEL[self.cfg.stream])
        sub = self.urls(CHANNEL["sub"]) if self.cfg.mode == "gerakan" else {}
        return {code: (url, sub.get(code, url)) for code, url in main.items()}

    async def _camera(self, out: Path, code: str, url: str, sub: str) -> None:
        if self.cfg.mode == "terus":
            await self._record(out, code, url, self.cfg.segment_s)
            return
        async with asyncio.TaskGroup() as tasks:
            tasks.create_task(self._record(out / "tmp", code, url, self.cfg.clip_s, at_clock=True))
            tasks.create_task(self._clips(out, code, sub))

    async def _clips(self, out: Path, code: str, sub: str) -> None:
        """Mode gerakan: the motion watch and the sweep of one camera's pieces, until cancelled."""
        tmp = out / "tmp"
        await asyncio.to_thread(tmp.mkdir, parents=True, exist_ok=True)
        motion, stop = Motion(sub), threading.Event()
        watch = asyncio.create_task(asyncio.to_thread(motion.watch, stop))
        try:
            while True:
                for piece in await asyncio.to_thread(
                    sweep, tmp, self.cfg.clip_s, time.time(), motion
                ):
                    await self._keep(piece, out, code)
                await asyncio.sleep(SWEEP_S)
        finally:
            stop.set()
            await asyncio.gather(watch, return_exceptions=True)

    async def _keep(self, piece: Path, out: Path, code: str) -> None:
        if self.plates is None:
            await asyncio.to_thread(piece.rename, out / piece.name)
            log.info("recording %s: %s kept (motion)", code, piece.name)
            return
        plate = await asyncio.to_thread(self.plates, piece)
        if plate is None:
            await asyncio.to_thread(piece.unlink, missing_ok=True)
            return
        await asyncio.to_thread(piece.rename, out / piece.name)
        log.info("recording %s: %s kept, plate %s", code, piece.name, plate)

    async def _record(
        self, out: Path, code: str, url: str, segment_s: int, at_clock: bool = False
    ) -> None:
        """One camera's ffmpeg, started again RETRY_S after it stops, until cancelled."""
        await asyncio.to_thread(out.mkdir, parents=True, exist_ok=True)
        while True:
            started = time.monotonic()
            with tempfile.NamedTemporaryFile("w", suffix=".ffconcat", delete=False) as f:
                f.write(playlist(url))  # mkstemp: 0600, only the edge's user reads it
            try:
                err = await self._ffmpeg(command(Path(f.name), out, segment_s, at_clock))
                log.warning(
                    "recording %s stopped after %.0f s: %s",
                    code, time.monotonic() - started, redact(err, url) or "no message",
                )  # fmt: skip
            except OSError:  # ffmpeg not installed
                log.exception("recording %s: ffmpeg did not start", code)
            finally:
                with suppress(FileNotFoundError):
                    os.remove(f.name)
            await asyncio.sleep(RETRY_S)

    async def _ffmpeg(self, args: list[str]) -> str:
        """Run ffmpeg until it exits; its error output. Cancelled: ffmpeg stopped first."""
        proc = await self.spawn(
            *args,
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.PIPE,
            env={**os.environ, "TZ": "UTC"},  # the file names' times
        )
        try:
            _, err = await proc.communicate()
        finally:
            if proc.returncode is None:
                proc.terminate()  # SIGTERM: ffmpeg closes the file it is writing
                await proc.wait()
        return (err or b"").decode(errors="replace").strip()[-500:]


async def serve() -> None:
    """The cameras from the Kamera ANPR page, followed as they change, recorded until cancelled."""
    cfg = load_config(os.environ.get("SPBE_CONFIG", "config.yaml"))
    if not cfg.recording.dir:
        log.info("recording: no recording.dir, nothing recorded")
        return
    engine = create_async_engine(cfg.db.url, pool_pre_ping=True)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    cams = AnprCameras(sessions, load_face_key(), CameraRegistry())
    try:
        async with asyncio.TaskGroup() as tasks:
            tasks.create_task(cams.run())
            plates = plate_reader(cfg.anpr, EDGE) if cfg.recording.mode == "gerakan" else None
            recorder = Recorder(cfg.recording, cams.stream_urls, plates=plates)
            tasks.create_task(recorder.run())
            tasks.create_task(event_evidence.serve(cfg, sessions, EDGE))
    finally:
        await engine.dispose()


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    asyncio.run(serve())


if __name__ == "__main__":
    main()

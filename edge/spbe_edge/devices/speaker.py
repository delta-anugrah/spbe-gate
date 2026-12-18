"""The gate speaker (spec 2026-12-16-suara-gate-design.md): the lanes' voice clips on the mini PC's
speaker through ALSA `aplay`, one at a time, from one background task. `say` only queues: a lane
never waits for a clip, and a missing speaker or a failing aplay is logged, never raised."""

import asyncio
import contextlib
import logging
import time
from collections import deque
from collections.abc import Callable
from pathlib import Path

from spbe_edge.config import SpeakerConfig

CLIPS = Path(__file__).resolve().parent.parent / "assets" / "suara"
# a fast visit says ~8 clips of ~2 s each plus a spelled plate's 11 short ones at most
QUEUE_MAX = 24  # full: the oldest clip drops
STALE_S = 20.0  # a clip queued longer than this is about a moment already gone
PLAY_TIMEOUT_S = 10.0  # each clip is 2-3 s; a hung aplay is killed
KILL_WAIT_S = 2.0  # a killed aplay that still does not exit is left to the OS
GAP_S = 0.2  # silence between two clips: trimmed tight, back to back they ran together
LOG_EVERY_S = 60.0
SPELL = "eja_"  # a spelled plate repeats letters ('B 1123'): never dropped as a duplicate
log = logging.getLogger(__name__)


class GateSpeaker:
    def __init__(self, cfg: SpeakerConfig, now: Callable[[], float] = time.monotonic) -> None:
        self._cfg, self._now = cfg, now
        self._queue: deque[tuple[str, float]] = deque(maxlen=QUEUE_MAX)
        self._ready = asyncio.Event()
        self._told_at: float | None = None

    def say(self, clip: str) -> None:
        """For the lanes when Setelan Gate's audio output is gate or both, and for "Tes suara"."""
        if self._cfg.driver == "off":
            self._warn("speaker off in config but audio_output=gate/both: %s not played", clip)
            return
        if not clip.startswith(SPELL) and any(c == clip for c, _ in self._queue):
            return  # already waiting: saying it twice only makes the queue lag
        self._queue.append((clip, self._now()))
        self._ready.set()

    async def run(self) -> None:
        """Play what `say` queued, oldest first, each to its end, until cancelled."""
        while True:
            await self._ready.wait()
            self._ready.clear()
            while self._queue:
                clip, at = self._queue.popleft()
                if self._now() - at > STALE_S:
                    continue
                try:
                    await self._play(clip)
                except Exception as e:  # the next clip may still play: nothing stops here
                    self._failed(clip, e)
                if self._queue:
                    await asyncio.sleep(GAP_S)

    async def _play(self, clip: str) -> None:
        if self._cfg.driver == "sim":
            # WARNING: the edge configures no logging, and Python prints only WARNING and up
            log.warning("speaker (sim): %s", clip)
            return
        device = ["-D", self._cfg.device] if self._cfg.device else []
        proc = await asyncio.create_subprocess_exec(
            "aplay",
            "-q",
            *device,
            str(CLIPS / f"{clip}.wav"),
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.PIPE,
        )
        try:
            _, err = await asyncio.wait_for(proc.communicate(), PLAY_TIMEOUT_S)
        except BaseException:  # timed out, or the edge stopping: no aplay left behind
            with contextlib.suppress(ProcessLookupError):  # it ended just now
                proc.kill()
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(proc.wait(), KILL_WAIT_S)
            raise
        if proc.returncode:
            raise RuntimeError(
                f"aplay exit {proc.returncode}: {err.decode(errors='replace')[:200]}"
            )

    def _failed(self, clip: str, e: Exception) -> None:
        self._warn("speaker: %s not played: %s", clip, repr(e))

    def _warn(self, msg: str, *args: object) -> None:
        """At most once a minute: a broken speaker would otherwise log every clip."""
        now = self._now()
        if self._told_at is None or now - self._told_at >= LOG_EVERY_S:
            self._told_at = now
            log.warning(msg, *args)

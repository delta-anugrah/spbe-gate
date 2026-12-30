"""The gate does the same with the evidence worker beside it (spbe_edge/event_evidence.py): every
scenario of test_events_gate_unchanged.py, compared the same way, with the recorder and, in a
process of its own as on a PC SPBE, the worker on recordings of the scenario's own minutes."""

import asyncio
import subprocess
import sys
import threading
import time
from collections import Counter
from collections.abc import Callable, Iterator
from datetime import datetime
from pathlib import Path

import pytest
import test_events_gate_unchanged as same
from conftest import FACE_KEY
from test_anpr_cameras import add_camera
from test_event_evidence import GREEN, WAY_IN, a_minute, drive
from test_event_evidence import Site as Recording
from test_events_gate_unchanged import FILES, HERE, Sessions, changes, gate_db, load, play
from test_vehicle_finder import T0

__all__ = ["gate_db"]
PIECE_S = 10
LIMIT_S = 2.0  # the gate decides within this (CLAUDE.md, latency)
DONE = {  # the word that says the worker was in the way as the mode means it
    "works": ("camera row", "loop row"),
    "raises": ("raised",),
    "holds": ("held", "locked"),
}


class Process:
    """tests/evidence_process.py, and how often it told each word."""

    def __init__(self, url: str, folder: Path) -> None:
        self.folder, pipe = folder, subprocess.PIPE
        script = [str(HERE / "evidence_process.py"), url]
        self.proc = subprocess.Popen(
            [sys.executable, *script], stdin=pipe, stdout=pipe, text=True, cwd=HERE
        )
        self.told: Counter[str] = Counter()
        threading.Thread(target=self._hear, daemon=True).start()

    def _hear(self) -> None:
        assert self.proc.stdout is not None
        for line in self.proc.stdout:
            self.told[line.strip()] += 1

    def say(self, word: str) -> None:
        assert self.proc.stdin is not None
        self.proc.stdin.write(f"{word}\n")
        self.proc.stdin.flush()

    async def hears(self, more: Callable[[], bool], limit_s: float) -> bool:
        end = time.monotonic() + limit_s
        while not more() and time.monotonic() < end:
            assert self.proc.poll() is None, "the worker's process is gone"
            await asyncio.sleep(0.002)
        return more()


@pytest.fixture(scope="module")
def process(pg_url: str, tmp_path_factory: pytest.TempPathFactory) -> Iterator[Process]:
    folder = tmp_path_factory.mktemp("bukti")
    for start in {load(path).start for path in FILES}:
        _recordings(folder / f"{start:%Y%m%d}", start)
    worker = Process(pg_url, folder)
    yield worker
    worker.proc.kill()
    worker.proc.wait()


def _recordings(folder: Path, start: datetime) -> None:
    """A truck in every minute from two before the scenario to three after its start."""
    film = Recording.__new__(Recording)
    film.tmp = film.dir = folder / "rekaman"
    film.dir.mkdir(parents=True)
    first = round((start - T0).total_seconds()) - 120
    minute = a_minute(drive(WAY_IN)), a_minute(drive(WAY_IN, GREEN), lead=12)
    shots = [shot for n in range(5) for shot in minute[n % 2]]
    for at in range(0, len(shots), PIECE_S):
        film.write(first + at, shots[at : at + PIECE_S])


async def beside(
    process: Process | None, mode: str, path: Path, db: Sessions, tmp: Path
) -> tuple[list[str], Counter[str], float]:
    """The scenario with the worker's process so; what the gate did, what the worker did during its
    steps, and the gate's slowest step in seconds."""
    fresh, listening, rested = same._fresh, same._listening, same._rested
    done, step, sc = same.Steady.done, same.Gate.step, load(path)
    slowest, busy, before, met = 0.0, False, Counter[str](), Counter[str]()
    during: Counter[str] = Counter()

    async def camera_too(db: Sessions) -> None:
        await fresh(db)
        await add_camera(db, FACE_KEY, None)

    async def begin(rec: same.Recorder) -> None:
        nonlocal busy, before, met
        await listening(rec)
        if process:
            before = met = process.told.copy()
            process.say(f"{mode} {process.folder / f'{sc.start:%Y%m%d}'} {sc.start.isoformat()}")
            busy = True

    async def timed(self: same.Steady) -> None:
        """All the gate does at one instant of its clock."""
        nonlocal slowest
        began = time.monotonic()
        await done(self)
        slowest = max(slowest, time.monotonic() - began)

    async def one_more() -> None:
        """The worker is in the way as `mode` means it before each step of the gate: it holds its
        rows until freed, or wrote or failed once more since the step before."""
        nonlocal met
        if process:
            since = before if mode == "holds" else met
            there = await process.hears(
                lambda: any((process.told - since)[w] for w in DONE[mode]), 20
            )
            assert there, f"{mode}: the worker was not in the way of this step"
            met = process.told.copy()

    async def beside_step(self: same.Gate, one: same.GateStep) -> None:
        if self._elapsed() > 0:  # the recorder's first round is what the worker needs
            await one_more()
        await step(self, one)

    async def free(rec: same.Recorder) -> None:
        nonlocal during, busy
        if process and busy:
            during, busy = process.told - before, False
            if mode == "holds":
                process.say("free")  # its rows are the recorder's to finish now
        await rested(rec)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(same, "_fresh", camera_too)
        patch.setattr(same, "_listening", begin)
        patch.setattr(same, "_rested", free)
        patch.setattr(same.Steady, "done", timed)
        patch.setattr(same.Gate, "step", beside_step)
        try:
            did, _ = await play(sc, db, "on" if process else "none", tmp)
        finally:
            if process:
                stopped = process.told["stopped"]
                process.say("stop")
                assert await process.hears(lambda: process.told["stopped"] > stopped, 30)
    # shown with -rP
    print(f"STEP {mode or 'none'} {path.stem} {slowest * 1000:.0f} ms {dict(during)}")
    return did, during, slowest


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.stem)
async def test_the_gate_is_unchanged_beside_the_worker(
    path: Path, process: Process, gate_db: Sessions, tmp_path: Path
) -> None:
    assert await process.hears(lambda: process.told["ready"] > 0, 60)
    before, _, _ = await beside(None, "", path, gate_db, tmp_path)

    for mode, words in DONE.items():
        after, during, slowest = await beside(process, mode, path, gate_db, tmp_path)

        if differs := changes(before, after):
            pytest.fail(f"the gate differs beside the worker: {mode}\n{differs}", pytrace=False)
        assert any(during[w] for w in words), f"{mode}: {dict(during)}, this run proves nothing"
        assert slowest < LIMIT_S

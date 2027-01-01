"""Pictures out of the plate camera's recording files, for event_evidence.py: small grey ones about
a second apart to find vehicles in, and the best full-size ones of the seconds a plate shows.

A file is scanned by its key frames alone (ffmpeg, which the recording needs anyway): decoding every
picture of a 1080p minute costs 7 to 11 s of CPU on a Mac, its key frames 0.1 s. At the site's 1440p
with a key frame a second they cost 2.6 s a minute, 4.7 to 5.1 s with the Mac in low power mode.
Only a file whose key frames are over KEY_S apart is decoded whole."""

import asyncio
import contextlib
import logging
import re
import signal
import time
from collections.abc import Awaitable, Callable, Iterator, Sequence
from datetime import UTC, datetime
from pathlib import Path

import cv2
import numpy as np
import numpy.typing as npt

from spbe_edge.devices.base import Image
from spbe_edge.recording_clips import piece_start, small_gray
from spbe_edge.vehicle_finder import Box, frames

log = logging.getLogger(__name__)

Small = npt.NDArray[np.uint8]
Timed = list[tuple[datetime, Small]]
Idle = Callable[[], Awaitable[None]]  # returns when the gate does not need the processor
SIZE = (320, 180)  # small_gray's
KEY_S = 2.1  # vehicle_finder takes pictures at most 2 s apart
STEP_S = 0.9  # nearer pictures would read as "stands still"
PER_S = 5  # pictures looked at in a second of a read window
KEPT = 3  # of a second's pictures: about 110 MB in a 6 s window at 1080p
SLICE_S = 0.05  # of work, then the gate is looked at again: 0.5 slowed a pass's first read by 70%
SEEK_S = 1.0  # a seek lands a little before the window
AROUND_S = 0.1  # a file's times and ffmpeg's differ by less
MARGIN = 1 / 16  # of the picture around the vehicle: one cell of the finder
MAX_SIDE, MAX_BYTES = 1920, 200_000  # the cloud's limits for a photo
PTS = re.compile(rb"pts_time:\s*([0-9.]+)")


async def small_pictures(piece: Path, idle: Idle) -> tuple[Timed, float | None]:
    """The file's small pictures, and the seconds between its key frames when those were enough;
    None: every picture was decoded. No pictures: the file is unreadable."""
    shots = await _key_frames(piece, idle)
    if len(shots) > 1:
        gaps = sorted((b[0] - a[0]).total_seconds() for a, b in zip(shots, shots[1:], strict=False))
        if (usual := gaps[int(0.9 * len(gaps))]) <= KEY_S:
            return shots, usual
    pictures: Timed = []
    await in_slices(_every_second(piece, pictures), idle)
    return pictures, None


async def in_slices(work: Iterator[None], idle: Idle) -> None:
    """All of `work` in a thread, SLICE_S at a time, each once the gate is idle."""
    more = True
    while more:
        await idle()
        more = await asyncio.to_thread(_slice, work)


def _slice(work: Iterator[None]) -> bool:
    end = time.monotonic() + SLICE_S
    return any(time.monotonic() >= end for _ in work)


async def _key_frames(piece: Path, idle: Idle) -> Timed:
    """[]: ffmpeg is missing, or it cannot tell the time of each picture. ffmpeg is
    stopped while the gate is not idle."""
    start = piece_start(piece)
    if start is None:
        return []
    scale = f"scale={SIZE[0]}:{SIZE[1]}:flags=bilinear,format=gray"
    near = f"select='isnan(prev_selected_t)+gte(t-prev_selected_t,{STEP_S})'"
    args = [
        "ffmpeg", "-nostdin", "-hide_banner", "-nostats", "-loglevel", "info",
        "-threads", "1", "-skip_frame", "nokey", "-i", str(piece),
        "-map", "0:v:0", "-vf", f"{near},{scale},showinfo",  # showinfo: the time of each, on stderr
        "-fps_mode", "passthrough", "-f", "rawvideo", "pipe:1",
    ]  # fmt: skip
    pipe, none = asyncio.subprocess.PIPE, asyncio.subprocess.DEVNULL
    await idle()
    try:
        proc = await asyncio.create_subprocess_exec(*args, stdin=none, stdout=pipe, stderr=pipe)
    except OSError:
        return []
    told = asyncio.create_task(proc.communicate())
    try:
        while not told.done():
            await _stopped_until(idle, proc)
            await asyncio.wait({told}, timeout=SLICE_S)
        raw, said = await told
    finally:  # read to its end: asyncio never sees a process end whose full pipe nobody reads
        if proc.returncode is None:
            with contextlib.suppress(ProcessLookupError):  # it was done
                proc.kill()
        await asyncio.wait({told})
    times = [start + float(t) for t in PTS.findall(said)]
    if len(raw) != len(times) * SIZE[0] * SIZE[1]:
        return []
    pictures = np.frombuffer(raw, np.uint8).reshape(-1, SIZE[1], SIZE[0])
    return [
        (datetime.fromtimestamp(t, UTC), np.asarray(cv2.GaussianBlur(p, (5, 5), 0), np.uint8))
        for t, p in zip(times, pictures, strict=True)
    ]


async def _stopped_until(idle: Idle, proc: asyncio.subprocess.Process) -> None:
    """Back once the gate is idle, `proc` standing still until then."""
    waiting = asyncio.ensure_future(idle())
    try:
        await asyncio.wait({waiting}, timeout=SLICE_S / 5)
        if waiting.done():
            return waiting.result()
        with contextlib.suppress(ProcessLookupError):  # it was done
            proc.send_signal(signal.SIGSTOP)
        try:
            await waiting
        finally:
            with contextlib.suppress(ProcessLookupError):
                proc.send_signal(signal.SIGCONT)
    finally:
        waiting.cancel()


def _every_second(piece: Path, pictures: Timed) -> Iterator[None]:
    for at, img in frames([piece], 1.0):
        pictures.append((at, np.asarray(small_gray(img), np.uint8)))
        yield


async def best_shots(
    pieces: Sequence[Path],
    window: tuple[datetime, datetime],
    box: Callable[[Small], Box | None],
    most: int,
    idle: Idle,
) -> list[Image]:
    """The vehicle cut out of the window's pictures, sharpest and largest first. The best of each
    second come before any second's next best: the largest may no longer show the plate."""
    seconds: dict[int, list[tuple[float, Image]]] = {}
    await in_slices(_best(pieces, window, box, seconds), idle)
    ranked = [(n, -score, i, img) for i, shots in seconds.items()
              for n, (score, img) in enumerate(shots)]  # fmt: skip
    return [img for *_, img in sorted(ranked, key=lambda r: r[:3])[:most]]


def picture_at(pieces: Sequence[Path], at: datetime, shot: list[Image]) -> Iterator[None]:
    """The whole picture of that moment, into `shot`."""
    for piece in pieces:
        for _, img in _between(piece, at.timestamp() - AROUND_S, at.timestamp() + 1):
            if img is not None:
                shot.append(img)
                return
            yield


def _best(
    pieces: Sequence[Path],
    window: tuple[datetime, datetime],
    box: Callable[[Small], Box | None],
    seconds: dict[int, list[tuple[float, Image]]],
) -> Iterator[None]:
    """The KEPT best of each second of the window, into `seconds`."""
    for piece in pieces:
        for t, img in _between(piece, window[0].timestamp(), window[1].timestamp()):
            yield
            if img is None:
                continue
            where = box(np.asarray(small_gray(img), np.uint8))
            if where is None:
                continue
            cut = _cut(img, where)
            gray = cv2.cvtColor(cut, cv2.COLOR_BGR2GRAY)
            sharp = float(cv2.Laplacian(gray, cv2.CV_32F).var())
            shots = seconds.setdefault(int(t - window[0].timestamp()), [])
            shots.append((sharp * cut.size / img.size, cut.copy()))
            shots.sort(key=lambda shot: -shot[0])
            del shots[KEPT:]


def _between(piece: Path, a: float, b: float) -> Iterator[tuple[float, Image | None]]:
    """The file's pictures from a to b, PER_S a second; None for each one passed over."""
    start = piece_start(piece)
    if start is None:
        return
    begin = max(0.0, a - start - SEEK_S)
    cap = cv2.VideoCapture(str(piece))
    try:
        if begin:
            cap.set(cv2.CAP_PROP_POS_MSEC, begin * 1000)
            if not cap.grab() or not begin <= cap.get(cv2.CAP_PROP_POS_MSEC) / 1000 <= a - start:
                cap.release()  # a cut file may not seek: from its start then
                cap.open(str(piece))
        done = -1
        while cap.grab():
            t = start + cap.get(cv2.CAP_PROP_POS_MSEC) / 1000
            if t > b:
                return
            if t < a or (step := int(t * PER_S + 0.05)) == done:
                yield t, None
                continue
            done = step
            ok, img = cap.retrieve()
            if ok:
                yield t, np.asarray(img, np.uint8)
    finally:
        cap.release()


def _cut(img: Image, box: Box) -> Image:
    h, w = img.shape[:2]
    x0, y0, x1, y1 = box
    return img[
        round(max(y0 - MARGIN, 0) * h) : round(min(y1 + MARGIN, 1) * h),
        round(max(x0 - MARGIN, 0) * w) : round(min(x1 + MARGIN, 1) * w),
    ]


def webp(img: Image, done: list[bytes]) -> Iterator[None]:
    """Within the cloud's limits, into `done`: less quality first, then fewer pixels."""
    scale = min(1.0, MAX_SIDE / max(img.shape[:2]))
    while True:
        size = max(1, round(img.shape[1] * scale)), max(1, round(img.shape[0] * scale))
        small = cv2.resize(img, size, interpolation=cv2.INTER_AREA) if scale < 1 else img
        for quality in (80, 65, 50):
            ok, data = cv2.imencode(".webp", small, [cv2.IMWRITE_WEBP_QUALITY, quality])
            if not ok:
                raise ValueError("webp encode failed")
            if len(data) <= MAX_BYTES:
                done.append(data.tobytes())
                return
            yield
        scale *= 0.75

"""Vehicles in a plate camera's recording, from one small grey picture a second: when each was at
the post, which way it went, and the seconds in which its plate could be seen.

A picture is cut into 16 x 9 cells, each compared with the empty road by its texture (the structure
part of SSIM), not its brightness: a truck in front of the lens or the sun coming out changes the
exposure of the whole picture. The largest patch of changed cells is the vehicle. The camera stands
beside the barrier with the post at the left edge of its picture (IN-1 at UJB), so a vehicle
entering appears on the road and goes off at the left, one leaving comes in at the left and gets
smaller on the road. A camera on the other side of its gate would need this mirrored.

Measured on the 30 clips of 2026-12-28 (daylight, dry): all nine whole passings found, none false.
The range beside a number is how far it alone can move before that breaks. Nine is a small sample.
Night, headlights and rain are unmeasured; a change of the whole picture at once is no vehicle."""

from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from itertools import chain, islice
from pathlib import Path
from typing import Literal

import cv2
import numpy as np
import numpy.typing as npt

from spbe_edge.devices.base import Image
from spbe_edge.recording_clips import moved, piece_start, small_gray

CELLS = (16, 9)  # of the 320 x 180 picture small_gray makes
FLAT = 20.0  # grey levels squared: a cell with less texture counts as plain; 2 to 320
SAME = 0.6  # a cell less like the road than this is changed; 0.3 to 0.85
# share of the picture that makes a vehicle: 0.15 to 0.40; the two people of 15:03 reach 0.12
NEAR = 0.25
GONE = 0.15  # under this it has left; 0.02 to 0.25
SEEN = 0.03  # least patch that tells a side, just outside a run; 0 to 0.15
NARROW = 10  # columns: a patch from the left edge no wider than this is at the post; 7 to 16
BEFORE = timedelta(seconds=6)  # entering: the plate shows for 3 to 6 s (design section 3); 1 to 8
AFTER = timedelta(seconds=3)  # leaving: it shows within 3 s of the tail; 2 to 5
PAUSE = timedelta(
    seconds=5
)  # pictures may be up to 2 s apart (at 3 s passings are lost); 2 s to 50 min
# shortcut: a vehicle standing longer than this becomes the road, a second reference if it happens
STUCK = timedelta(minutes=10)  # so a changed scene (night picture, moved camera) heals; from 2 min
LEARN = 600  # first pictures whose median is the empty road: it must be empty in most; 60 to 1800

Side = Literal["POST", "ROAD"]
Cells = npt.NDArray[np.bool_]


@dataclass(frozen=True)
class Sighting:
    """One vehicle near the post, from start to end. direction None: the pictures do not show it,
    or it went back the way it came (turned_back). Its plate is looked for in read_from to
    read_to."""

    start: datetime
    end: datetime
    direction: Literal["IN", "OUT"] | None
    read_from: datetime
    read_to: datetime
    turned_back: bool


@dataclass(frozen=True)
class _Look:
    at: datetime
    patch: Cells  # the largest patch of changed cells
    still: bool  # nothing moved since the picture before

    @property
    def size(self) -> float:
        return float(self.patch.mean())

    @property
    def at_post(self) -> bool:
        return bool(self.patch[:, :2].any())


def _mean(a: npt.NDArray[np.float32]) -> npt.NDArray[np.float32]:
    return np.asarray(cv2.resize(a, CELLS, interpolation=cv2.INTER_AREA), np.float32)


def _patch(gray: npt.NDArray[np.float32], road: npt.NDArray[np.float32]) -> Cells:
    mg, mr = _mean(gray), _mean(road)
    both = _mean(gray * road) - mg * mr
    spread = _mean(gray * gray) - mg * mg + _mean(road * road) - mr * mr
    changed = ((2 * both + FLAT) / (spread + FLAT) < SAME).astype(np.uint8)
    _, labels, stats, _ = cv2.connectedComponentsWithStats(changed, connectivity=4)
    if len(stats) < 2:
        return np.zeros(changed.shape, np.bool_)
    return np.asarray(labels == 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA])), np.bool_)


def _side(edge: _Look, outer: _Look | None) -> Side | None:
    """Where the vehicle was at an end of its run: edge is the run's own picture there, outer the
    one just outside the run. None: it filled the picture at once, or the recording ends there."""
    if outer is None:
        return None
    if not edge.at_post:
        return "ROAD"
    if np.flatnonzero(edge.patch.any(axis=0))[-1] < NARROW:
        return "POST"
    if outer.size < SEEN:
        return None
    return "POST" if outer.at_post else "ROAD"


def _sighting(before: _Look | None, run: Sequence[_Look], after: _Look | None) -> Sighting | None:
    came, went = _side(run[0], before), _side(run[-1], after)
    if before and came is None and went is None:
        return None  # the whole picture changed at once: light or noise
    direction: Literal["IN", "OUT"] | None = None
    if after and came != went:
        direction = "IN" if came == "ROAD" else "OUT" if went == "ROAD" else None
    start, end = run[0].at, run[-1].at
    if came == "ROAD":
        read_to = before.at if before else start
        for look in run:
            if look.at_post or look.still:
                break
            read_to = look.at
        read_from = read_to - BEFORE
    else:
        tail = end if after is None else after.at
        for look in reversed(run):
            if look.at_post:
                break
            tail = look.at
        read_from, read_to = tail, tail + AFTER
    return Sighting(start, end, direction, read_from, read_to, came is not None and came == went)


def find(frames: Iterable[tuple[datetime, Image]]) -> list[Sighting]:
    """Every vehicle that came near the post, in order. frames: about one picture a second; a
    pause of more than PAUSE ends a run, files that follow each other are one stream."""
    grays = ((at, np.asarray(small_gray(frame), np.uint8)) for at, frame in frames)
    first = list(islice(grays, LEARN))
    if not first:
        return []
    road = np.asarray(np.median([g for _, g in first[::5]], axis=0), np.float32)
    moved_at, prev = first[0]
    found: list[Sighting | None] = []
    last: _Look | None = None
    before: _Look | None = None
    run: list[_Look] = []
    for at, small in chain(first, grays):
        gray, still = small.astype(np.float32), not moved(prev, small)
        prev = small
        if last and at - last.at > PAUSE:
            if run:
                found.append(_sighting(before, run, None))
            last, run, moved_at = None, [], at
        if not still:
            moved_at = at
        look = _Look(at, _patch(gray, road), still)
        if run and at - moved_at > STUCK:
            found.append(_sighting(before, run, None))
            road, last, run = gray.copy(), None, []
            continue
        if run and (look.size < GONE or not (look.patch & run[-1].patch).any()):
            found.append(_sighting(before, run, look))
            last, run = run[-1], []
        if run:
            run.append(look)
        elif look.size >= NEAR:
            before, run = last, [look]
        else:
            road += np.sign(gray - road)
        last = look
    if run:
        found.append(_sighting(before, run, None))
    return [s for s in found if s]


def frames(pieces: Sequence[Path], step_s: float) -> Iterator[tuple[datetime, Image]]:
    """One picture every step_s of each recording file, in the order given, at the camera's full
    size. A file whose name is not a start time, or that does not open, gives none."""
    done = -1
    for piece in pieces:
        start = piece_start(piece)
        if start is None:
            continue
        cap = cv2.VideoCapture(str(piece))
        try:
            while cap.grab():
                offset = cap.get(cv2.CAP_PROP_POS_MSEC) / 1000
                # by the clock, so the end of a file and the start of the next give one picture
                if (step := int((start + offset) / step_s + 0.05)) == done:
                    continue
                done = step
                ok, frame = cap.retrieve()
                if ok:
                    yield (
                        datetime.fromtimestamp(start + offset, UTC),
                        np.asarray(frame, np.uint8),
                    )
        finally:
            cap.release()

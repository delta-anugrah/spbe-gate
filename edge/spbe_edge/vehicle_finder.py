"""Vehicles in a plate camera's recording, from one small grey picture every one or two seconds:
when each was at the post, which way it went, the seconds in which its plate could be seen, and the
spans in which nothing can be said.

Conditions. The camera stands beside the barrier with the post at the left edge of its picture (IN-1
at UJB): a vehicle entering appears on the road and goes off at the left, one leaving comes in at
the left and gets smaller on the road. Pictures at most 2 s apart. Daylight, dry: the numbers below
come from 30 clips of 2026-12-28 with nine whole passings, a small sample; the range beside a number
is how far it alone was moved with all nine still found and none false, at 1 s and at 2 s. Real
night, real headlights and rain are unmeasured: a picture with too little texture is given as blind.

How. A picture is cut into 16 x 9 cells, each compared with the empty road by its fine texture, not
its brightness, so exposure, sun and a beam on the road change little. The largest patch of changed
cells is the vehicle. It is on the ROAD while the left edge is free, at the POST while it covers
only the left part; a change from one to the other is one passing.

The empty road is the picture that comes back after something large hid it. A truck standing there
for minutes never does, so it is never taken for the road. Until a road has come back once nothing
is given; then everything since that road was first seen is. When the road stays away and another
picture comes back twice (the camera was moved, the light is another), that one is the road from its
first sight, and the time between is blind.

Limits. Two vehicles less than 1 s apart (2 s with pictures 2 s apart) may be given as one, and not
always as `more`. A vehicle that leaves right behind another often has no way: its start was hidden.
A parked vehicle is taken for the road if a twin of it stops on the very same spot before the road
is seen twice. A camera shaking by 1.5 of the 320 pixels or more gives wrong ways (in the clips it
shakes by 0.17 at most), and a person in textured clothes who fills about half the picture's width
(0.53) or more can still get a way."""

import logging
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Literal

import cv2
import numpy as np
import numpy.typing as npt

from spbe_edge.devices.base import Image
from spbe_edge.recording_clips import moved, piece_start, small_gray

log = logging.getLogger(__name__)

CELLS = (16, 9)  # of the 320 x 180 picture small_gray makes
FINE = 4.0  # sigma in pixels, only finer detail is compared; 2 to 12
FLAT = 10.0  # grey levels squared, a cell with less detail is plain; 2.5 to 40
SAME = 0.6  # a cell less like the road than this is changed; 0.55 to 0.8
TEXTURE = 0.5  # share of cells with detail in a usable picture; 0.1 to 0.85
NEAR = 0.25  # share of the picture that starts a run; 0.16 to 0.4
GONE = 0.15  # under this the road is back; 0.08 to 0.24
PEAK = 0.55  # a vehicle reaches this, counted in cells with detail; 0.3 to 0.6
SEEN = 0.03  # least patch, or growth of it, that counts; 0.007 to 0.06
NARROW = 10  # columns, a patch from the left edge no wider is at the POST; 6 to 12
BEFORE = timedelta(seconds=6)  # entering: the plate shows for 3 to 6 s (design section 3); 5 to 10
AFTER = timedelta(seconds=3)  # leaving: it shows within 3 s of the tail; 2 to 5
PAUSE = timedelta(seconds=5)  # pictures further apart are not one stream
ROADS = 8  # pictures tried as the road at a time; 2 to 16
LONG = 1000  # looks kept of one run: its first and its last ones

Side = Literal["POST", "ROAD"]
Array = npt.NDArray[np.float32]
Cells = npt.NDArray[np.bool_]
Window = tuple[datetime, datetime]
Box = tuple[float, float, float, float]  # left, top, right, bottom as fractions of the picture
Known = list[tuple[int, Side]]  # a picture of the run and where the vehicle was in it


@dataclass(frozen=True)
class Sighting:
    """One vehicle at the post, from start to end. direction None: the pictures do not show it.
    turned_back: it came near and went back without passing. more: perhaps more than one vehicle,
    or one that went back after it reached the post. The plate is looked for in read_from to
    read_to and, when the way is not sure or `more`, in `also`, the window at the other end."""

    start: datetime
    end: datetime
    direction: Literal["IN", "OUT"] | None
    read_from: datetime
    read_to: datetime
    turned_back: bool
    more: bool = False
    also: Window | None = None


@dataclass(frozen=True)
class Blind:
    """From start to end the pictures cannot say whether a vehicle passed. ROAD: the empty road was
    not known (the start, a moved camera, another light); DARK: too little texture; UNCLEAR: a thing
    near the post, too small for a truck or without its texture (a person, a light); GAP: no
    pictures for more than PAUSE. looks, of an UNCLEAR one: its pictures and how much of each the
    thing covers."""

    start: datetime
    end: datetime
    reason: Literal["ROAD", "DARK", "UNCLEAR", "GAP"]
    looks: tuple[tuple[datetime, float], ...] = field(default=(), compare=False, repr=False)


Found = Sighting | Blind


@dataclass(frozen=True)
class _Detail:
    fine: Array
    mean: Array
    var: Array

    @staticmethod
    def of(gray: Array) -> "_Detail":
        fine = gray - np.asarray(cv2.GaussianBlur(gray, (0, 0), FINE), np.float32)
        mean = _cells(fine)
        return _Detail(fine, mean, np.maximum(_cells(fine * fine) - mean * mean, 0))


@dataclass(frozen=True)
class _Look:
    at: datetime
    patch: Cells  # the largest patch of changed cells
    solid: float  # share of the picture: its cells with detail of their own
    still: bool  # nothing moved since the picture before

    @property
    def size(self) -> float:
        return float(self.patch.mean())

    @property
    def side(self) -> Side | None:
        """None: it covers the left edge and more than the left part, or there is nothing."""
        columns = np.flatnonzero(self.patch.any(axis=0))
        if not len(columns):
            return None
        return "ROAD" if columns[0] > 1 else "POST" if columns[-1] < NARROW else None


def _cells(a: Array) -> Array:
    return np.asarray(cv2.resize(a, CELLS, interpolation=cv2.INTER_AREA), np.float32)


def _look(at: datetime, now: _Detail, road: _Detail, still: bool) -> _Look:
    both = _cells(now.fine * road.fine) - now.mean * road.mean
    alike = (2 * both + FLAT) / (now.var + road.var + FLAT)
    # the same detail, only stronger or weaker: light on the road, not a vehicle
    lit = both / (np.sqrt(now.var * road.var) + 1)
    changed = ((alike < SAME) & (lit < SAME)).astype(np.uint8)
    _, labels, stats, _ = cv2.connectedComponentsWithStats(changed, connectivity=4)
    patch = np.zeros(changed.shape, np.bool_)
    if len(stats) > 1:
        patch = np.asarray(labels == 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA])), np.bool_)
    return _Look(at, patch, float((patch & (now.var > FLAT)).mean()), still)


def _end(look: _Look, outer: _Look | None) -> Side | None:
    """Where the vehicle was at an end of its run; outer: the picture just outside it. A vehicle on
    the road is seen small for seconds, so one that fills the picture next to an empty road came or
    went by the post."""
    if look.side or outer is None:
        return look.side
    return "POST" if outer.size < SEEN else outer.side


def _front(run: Sequence[_Look], before: _Look | None) -> Window:
    """The seconds before it reached the post or stood still."""
    to = before.at if before else run[0].at
    for look in run:
        if look.side != "ROAD" or look.still:
            break
        to = look.at
    return to - BEFORE, to


def _tail(run: Sequence[_Look], after: _Look | None) -> Window:
    """The seconds after its tail left the post."""
    start = after.at if after else run[-1].at
    for look in reversed(run):
        if look.side != "ROAD":
            break
        start = look.at
    return start, start + AFTER


def _sighting(
    run: Sequence[_Look],
    before: _Look | None,
    after: _Look | None,
    direction: Literal["IN", "OUT"] | None,
    more: bool = False,
    turned_back: bool = False,
) -> Sighting:
    front, tail = _front(run, before), _tail(run, after)
    main, other = (tail, front) if direction == "OUT" else (front, tail)
    also = other if more or direction is None else None
    return Sighting(run[0].at, run[-1].at, direction, *main, turned_back, more, also)


def _seen_moving(run: Sequence[_Look], known: Known, changes: list[int]) -> list[int]:
    """The changes without those between two others that no vehicle was seen to make. One on its way
    in grows on the road, one on its way out shrinks there; without that the largest patch only went
    from one vehicle to the next, and two leaving have no one entering between them."""
    kept = changes[:1]
    for k in range(1, len(changes) - 1):
        entering = known[changes[k]][1] == "POST"
        a, b = (changes[k - 1], changes[k]) if entering else (changes[k], changes[k + 1])
        sizes = [run[i].size for i, _ in known[a:b]]
        if sizes[-1 if entering else 0] >= min(sizes) + GONE:
            kept.append(changes[k])
    return kept + changes[1:][-1:]


def _unclear(run: Sequence[_Look]) -> Blind:
    looks = tuple((look.at, look.size) for look in run)
    return Blind(run[0].at, run[-1].at, "UNCLEAR", looks)


def _passings(before: _Look | None, run: Sequence[_Look], after: _Look | None) -> list[Found]:
    """What one run was: the vehicle's changes between ROAD and POST, each a passing."""
    if max(look.solid for look in run) < PEAK:
        return [_unclear(run)]
    sides = [look.side for look in run]
    ends = _end(run[0], before), _end(run[-1], after)
    if not any(sides) and before and after and ends == ("POST", "POST"):
        return [_unclear(run)]  # the whole picture at once and back
    known: Known = [(i, side) for i, side in enumerate(sides) if side]
    if ends[0] and (not known or known[0][0] > 0):
        known.insert(0, (0, ends[0]))
    if ends[1] and known[-1:] != [(len(run) - 1, ends[1])]:
        known.append((len(run) - 1, ends[1]))
    changes = [k for k in range(1, len(known)) if known[k][1] != known[k - 1][1]]
    if not changes:
        whole = bool(ends[0] and ends[1])
        back = whole and all(sides)
        return [_sighting(run, before, after, None, whole and not back, back)]
    all_changes, changes = changes, _seen_moving(run, known, changes)
    # between two changes: cut where the least of the vehicle is seen
    cuts = [0]
    for a, b in zip(changes, changes[1:], strict=False):
        stretch = range(known[a][0], known[b - 1][0] + 1)
        cuts.append(max(min(stretch, key=lambda i: run[i].size), cuts[-1] + 1))
    cuts.append(len(run))
    found: list[Found] = []
    small = len(changes) < len(all_changes)
    for k, (a, b) in enumerate(zip(cuts, cuts[1:], strict=False)):
        done = known[changes[k]][0]
        if max(look.solid for look in run[a : done + 1]) < PEAK:
            small = True  # a person, or one vehicle going as the next one comes
            continue
        again = any(side is None for side in sides[done + 1 : b])
        way: Literal["IN", "OUT"] = "IN" if known[changes[k]][1] == "POST" else "OUT"
        outer = before if a == 0 else run[a - 1], after if b == len(run) else run[b]
        found.append(_sighting(run[a:b], *outer, way, more=again))
    if small or not found:
        found = [replace(s, more=True) for s in found if isinstance(s, Sighting)]
    return found or [_sighting(run, before, after, None, more=True)]


class _Road:
    """One picture tried as the empty road, and what was seen against it since."""

    def __init__(self, at: datetime, gray: Array, detail: _Detail) -> None:
        self.gray, self.detail = gray.copy(), detail
        self.born = self.seen = at
        self.returns = 0
        self.found: list[Found] = []
        self._hidden = False
        self._before: _Look | None = None
        self._run: list[_Look] = []
        self._small: list[_Look] = []  # the last looks, while nothing is near

    def look(self, at: datetime, gray: Array, detail: _Detail, still: bool) -> bool:
        """True: this picture is the road."""
        look = _look(at, detail, self.detail, still)
        run = self._run
        if run and (look.size < GONE or not (look.patch & run[-1].patch).any()):
            self.found += _passings(self._before, run, look)
            self._run, self._small = [], [run[-1]]
        if self._run:
            if still and len(run) > 1 and run[-1].still and run[-2].still:
                run.pop()  # a parked truck takes no memory
            run.append(look)
            if len(run) > LONG:
                del run[LONG // 2]
        elif look.size >= NEAR:
            # small and not growing: the one that just left, or the light, not this one coming
            sizes = [s.size for s in self._small if s.at >= at - BEFORE]
            own = sizes and (sizes[-1] < SEEN or sizes[-1] >= min(sizes) + SEEN)
            self._before, self._run = self._small[-1] if own else None, [look]
        else:
            self.gray += np.sign(gray - self.gray)  # it follows the light, a grey level a picture
            self.detail = _Detail.of(self.gray)
            self._small = [*self._small[-ROADS:], look]
        self._hidden = self._hidden or look.solid >= PEAK
        if look.size >= GONE:
            return False
        self.returns += self._hidden
        self._hidden, self.seen = False, at
        return True

    def cut(self) -> None:
        """The stream stops here: what is in view has no end."""
        if self._run:
            self.found += _passings(self._before, self._run, None)
        self._run, self._small = [], []


class VehicleFinder:
    """One camera. Feed it the small grey pictures of its files in time order, file after file; it
    gives what is certain, in order, a passing once the road is back."""

    def __init__(self) -> None:
        self._road: _Road | None = None
        self._tried: list[_Road] = []
        self._start: datetime | None = None  # since then no road is known
        self._dark: datetime | None = None
        self._at: datetime | None = None
        self._small: npt.NDArray[np.uint8] | None = None

    @property
    def settled(self) -> datetime | None:
        """Everything up to here has been given; None: nothing yet. Later than this, silence does
        not mean that no vehicle passed."""
        return self._road.seen if self._road else None

    @property
    def dark(self) -> bool:
        return self._dark is not None

    def feed(self, at: datetime, small: npt.NDArray[np.uint8]) -> list[Found]:
        """small: small_gray of the camera's picture. A pause, or a clock that steps back, ends
        what is in view."""
        found: list[Found] = []
        if self._at and self._small is not None and timedelta() < at - self._at <= PAUSE:
            still = not moved(self._small, small)
        else:
            still = True
            found += self._light()
            self._cut()
            if self._at and at > self._at:
                found.append(Blind(self._at, at, "GAP"))
        self._at, self._small = at, small
        self._start = self._start or at
        gray = small.astype(np.float32)
        detail = _Detail.of(gray)
        if float((detail.var > FLAT).mean()) < TEXTURE:
            if self._dark is None:
                self._dark = at
                self._cut()
            return found
        found += self._light()
        if self._road and self._road.look(at, gray, detail, still):
            self._tried = []
            return found + self._take(self._road)
        known = [road.look(at, gray, detail, still) for road in self._tried]
        for road in self._tried:
            if road.returns >= (2 if self._road else 1):
                since = self._road.seen if self._road else self._start
                if road.born > since:
                    found.append(Blind(since, road.born, "ROAD"))
                self._road, self._tried = road, []
                return found + self._take(road)
        if still and not any(known):
            self._tried.append(_Road(at, gray, detail))
            if len(self._tried) > ROADS:
                self._tried.remove(min(self._tried, key=lambda road: road.seen))
        return found

    def end(self) -> list[Found]:
        """No more pictures: what is still open, without a way, and the blind span it lies in."""
        found = self._light()
        self._cut()
        if self._at is None or self._start is None:
            return found
        since = self._road.seen if self._road else self._start
        if self._road:
            for s in self._take(self._road):
                if isinstance(s, Sighting) and s.end > since:
                    other = s.end, s.end + AFTER
                    if s.direction == "OUT":
                        other = s.start - BEFORE, s.start
                    s = replace(s, direction=None, turned_back=False, also=s.also or other)
                found.append(s)
        if since < self._at:
            found.append(Blind(since, self._at, "ROAD"))
        self.__init__()  # type: ignore[misc]
        return found

    def box(self, small: npt.NDArray[np.uint8]) -> Box | None:
        """Where the vehicle is in one of the camera's pictures; None: only the road."""
        if self._road is None or self._at is None:
            return None
        now = _Detail.of(small.astype(np.float32))
        patch = _look(self._at, now, self._road.detail, False).patch
        if patch.mean() < SEEN:
            return None
        x, y, w, h = cv2.boundingRect(patch.astype(np.uint8))
        return x / CELLS[0], y / CELLS[1], (x + w) / CELLS[0], (y + h) / CELLS[1]

    def _take(self, road: _Road) -> list[Found]:
        found, road.found = road.found, []
        return found

    def _light(self) -> list[Found]:
        if self._dark is None or self._at is None:
            return []
        dark, self._dark = Blind(self._dark, self._at, "DARK"), None
        return [dark]

    def _cut(self) -> None:
        for road in (*self._tried, *([self._road] if self._road else [])):
            road.cut()


def scan(frames: Iterable[tuple[datetime, Image]]) -> list[Found]:
    """Everything in one stream of camera pictures, sightings and blind spans."""
    finder = VehicleFinder()
    found = []
    for at, frame in frames:
        found += finder.feed(at, np.asarray(small_gray(frame), np.uint8))
    return found + finder.end()


def find(frames: Iterable[tuple[datetime, Image]]) -> list[Sighting]:
    """The vehicles alone: no sighting does not mean that none passed, see scan."""
    return [s for s in scan(frames) if isinstance(s, Sighting)]


def frames(
    pieces: Sequence[Path], step_s: float, read: dict[Path, float] | None = None
) -> Iterator[tuple[datetime, Image]]:
    """One picture every step_s of each recording file, in the order given, at the camera's full
    size. A file whose name is not a start time, or that does not open, gives none; the log says so.
    read, when given, gets the second each file was read to: a cut or damaged one ends early and
    does not know it, so compare with the next one's start."""
    done = -1
    read = {} if read is None else read
    for piece in pieces:
        start = piece_start(piece)
        if start is None:
            log.warning("recording %s: its name is not a start time", piece.name)
            continue
        cap = cv2.VideoCapture(str(piece))
        read[piece] = 0.0
        opened = False
        try:
            while cap.grab():
                opened = True
                read[piece] = offset = cap.get(cv2.CAP_PROP_POS_MSEC) / 1000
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
        if not opened:
            log.warning("recording %s: unreadable", piece.name)

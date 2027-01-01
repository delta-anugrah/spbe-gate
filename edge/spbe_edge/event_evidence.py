"""The plate and photo of every passing, from the plate camera's recording, after the fact (design
2026-12-29-gate-events): beside the recorder of mode terus, in its process, and never in the way
of the gate or the recording.

Each finished file is looked through for vehicles (vehicle_finder.py). A vehicle gets its plate and
one photo; its PASSAGE row, which the edge wrote from the loop, is completed and judged again, or a
new one is written for a vehicle the loop missed. No pictures are read while a pass is open.

A loop passing judged NO with nothing but the loop to say so is `checking` until the recording says
what stood there. Nothing: NO_VEHICLE. Something the finder cannot tell (UNCLEAR): the road user
model looks at MOST_LOOKS of its pictures, once; a truck stays NO, only people are NO_VEHICLE, a
motorcycle is MOTORCYCLE. Whatever is not sure is NOT_SEEN. All three are UNKNOWN, never NO.

Which file when. Files of the last FRESH come first, in time order. Older ones only while none of
those waits: in blocks of SLOT, the newest block first, in time order inside. The finder must know
the empty road, so a new stretch is fed the LEAD before it as well, without handling its vehicles;
a vehicle belongs to the stretch it ends in. What is done is kept per camera in sync_state, as
spans, with each vehicle's row in one transaction: a restart repeats a file, never a vehicle. A file
that raises is tried TRIES times and passed over; only a database that is away stops the work.

What the camera may change of a loop passing's verdict: NO becomes UNKNOWN, YES becomes UNKNOWN
PLATE_DIFFERS, and nothing ever becomes YES or NO. A read near a plate the row or its pass already
has is a misread of it; another plate counts against a YES only when it was read twice.

Two processes write site_events: every change here is made on the locked row, read again."""

import asyncio
import copy
import json
import logging
import time
import traceback
import uuid
from collections.abc import Callable, Container, Iterable, Iterator, Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Literal, Protocol
from zoneinfo import ZoneInfo

import cv2
from sqlalchemy import select
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from spbe_edge.clock import Clock, SystemClock
from spbe_edge.config import AnprConfig, LaneConfig, Settings
from spbe_edge.db import repo
from spbe_edge.db.models import Attempt, EventPhoto, SiteEvent, SyncState
from spbe_edge.devices.base import Image
from spbe_edge.event_photos import EventPhotos
from spbe_edge.event_pictures import (
    Small,
    Timed,
    best_shots,
    in_slices,
    picture_at,
    small_pictures,
    webp,
)
from spbe_edge.events import (
    ALIVE,
    CARRIED,
    HORIZON,
    JUDGE_ROWS,
    JUMP,
    LINGERS,
    NEAR,
    REVERSED,
    STILL,
    _id_at,
    _loop_name,
    _refused,
    _row,
    _store,
    around,
    trucks,
)
from spbe_edge.passages import Around, Vehicle, judge, same_plate
from spbe_edge.recording_clips import piece_start
from spbe_edge.vehicle_finder import (
    AFTER,
    BEFORE,
    Blind,
    Box,
    Found,
    Sighting,
    VehicleFinder,
    Window,
)
from spbe_edge.vision import onnx
from spbe_edge.vision.anpr.base import PlateBox, PlateDetector, PlateOcr
from spbe_edge.vision.anpr.claude import build_claude_reader
from spbe_edge.vision.anpr.engine import load_anpr
from spbe_edge.vision.anpr.number_row import number_row
from spbe_edge.vision.anpr.pipeline import FrameReading, close_up, plate_shaped
from spbe_edge.vision.anpr.plate_rules import Plate, normalize
from spbe_edge.vision.anpr.ppocr import DET_MAX_SIDE
from spbe_edge.vision.road_users import RoadUsers, Shares, is_vehicle, who

UNTIL = "evidence_until"  # sync_state: what is done, per camera
ASKED = "evidence_claude"  # sync_state: the day and how often Claude was asked on it
AGAIN_S = 60.0  # after a failure, and between two looks at the switch while it is off
EVERY_S = 30.0  # between two looks for finished files
LATE = timedelta(seconds=60)  # the edge has written the loop's own passing by then
FRESH = timedelta(hours=2)
SLOT_S = 7200
LEAD = timedelta(minutes=10)
WAITS = timedelta(minutes=10)  # for the row of a vehicle that is still on the loop
TRIES = 2  # of a file that raises
GIVE_UP = timedelta(hours=1)  # without a recording
HOLE = timedelta(seconds=60)  # between two files; ffmpeg alone starts again within 10 s
JOINED = timedelta(seconds=5)  # the finder's own PAUSE
PAUSED = timedelta(minutes=5)  # a truck in view before and after a longer pause may be another
APART_S = 0.9  # a file's first picture may be the last of the one before it
COARSE_S = 1.5  # pictures further apart gave wrong ways to trucks nose to tail
CLOSE = timedelta(seconds=3)
BUSY = timedelta(minutes=5)  # an open pass holds the reading up this long at most
ROWS = timedelta(days=3)  # how far back rows are still closed
PICTURES = 12  # of one vehicle
ENOUGH = 2  # equal reads
SHOWN = timedelta(seconds=6)  # from its start: where a photo without a plate is looked for
A_PICTURE = timedelta(seconds=0.2)  # best_shots takes five a second
PLATES_FROM = 0.35  # of the vehicle's height: no plate is higher
MOST_LOOKS = 4  # pictures the road user model sees of one passing
LOOKS_APART = timedelta(seconds=2)
LOOK_S = 15.0  # of work on them: no further picture is begun
OWN = timedelta(seconds=2)  # around the loop's own time: its pictures come first
MIN_DIGITS = 3  # an address painted on the truck reads as a plate with fewer
CLAUDE_A_DAY = 100
BEHIND = timedelta(minutes=30)  # further behind, or without the road, is worth a line in the log
BLIND = {
    None: "sees the road again",
    "DARK": "too dark to see a vehicle",
    "ROAD": "the empty road is not known, no vehicle can be seen",
}
log = logging.getLogger(__name__)

Way = Literal["IN", "OUT"]
Span = tuple[datetime, datetime]
Reading = tuple[int, FrameReading, Image]  # which window, what was read, the picture
Said = Literal["VEHICLE", "NO_VEHICLE", "MOTORCYCLE", "NOT_SEEN"]  # of a loop passing judged NO


class ClaudeReader(Protocol):
    async def read(self, img: Image) -> tuple[Plate, str] | None: ...


class Looker(Protocol):
    def look(self, img: Image) -> Shares: ...


@dataclass(frozen=True)
class Car:
    """What the pictures say of one vehicle. img: its best picture."""

    plate: str | None
    img: Image | None
    box: PlateBox | None = None  # the plate in img
    window: int = 0  # of the sighting: 0 its own, 1 the one at the other end
    by: str = "camera"
    sure: bool = True  # read twice: enough to say it is not the plate somebody else saw
    pictures: int = 0  # looked at, for the log
    reads: int = 0  # of them equal


@dataclass(frozen=True)
class Piece:
    """A recording file. whole: ffmpeg no longer writes it."""

    path: Path
    start: datetime
    end: datetime
    whole: bool


@dataclass
class _Stretch:
    """Files read one after the other with one finder."""

    own: datetime  # a vehicle that ended before is another stretch's
    last: Path | None = None  # the file read last
    at: datetime | None = None  # its last picture
    finder: VehicleFinder = field(default_factory=VehicleFinder)
    prev: Sighting | None = None
    knows: datetime | None = None  # seen and blind are whole from here on, no further back
    seen: list[Span] = field(default_factory=list)
    blind: list[Blind] = field(default_factory=list)
    unseeing: str | None = None  # why nothing can be said now, as logged

    def what(self, a: datetime, b: datetime) -> Said | list[Blind] | None:
        """What was there from a to b, or the spans that do not say; None: this stretch cannot
        tell."""
        settled = self.finder.settled
        if settled is None or b > settled or self.knows is None or a <= self.knows:
            return None
        if any(x <= b and a <= y for x, y in self.seen):
            return "VEHICLE"
        return [f for f in self.blind if f.start <= b and a <= f.end] or "NO_VEHICLE"

    def why_blind(self) -> str | None:
        settled = self.finder.settled
        if self.finder.dark:
            return "DARK"
        lost = self.at is not None and (settled is None or self.at - settled > BEHIND)
        return "ROAD" if lost else None


def merge(
    existing: Sequence[SiteEvent], s: Sighting, plate: str | None, sure: bool = True
) -> SiteEvent | None:
    """The passing this vehicle is: at the same time, or NEAR it. Another plate is another vehicle,
    but at the same time only a surely read one that is no misread of the row's. Another tag or way
    is too, except at the same time: one of the two was misread then."""
    best: tuple[bool, timedelta] | None = None
    found = None
    for r in existing:
        apart = max(r.at - s.end, s.start - (r.until or r.at))
        theirs, tag, way = (r.data.get(k) for k in ("plate", "tag_plate", "direction"))
        if apart > NEAR:
            continue
        if apart <= timedelta(0):
            if plate and theirs and sure and not _misread(plate, theirs):
                continue
        elif (
            (plate and theirs and not same_plate(plate, theirs))
            or (plate and tag and not same_plate(plate, tag))
            or (s.direction and way and s.direction != way)
        ):
            continue
        named = bool(plate) and any(p and same_plate(plate or "", p) for p in (theirs, tag))
        if best is None or (named, -apart) > best:
            best, found = (named, -apart), r
    return found


def _named(read: Iterable[str | None], a: Around) -> str | None:
    """The plate of the one pass that all these reads, right or a misread, are of."""
    plates = [p for p in read if p]
    passes = [r.plate for r in a.raises if r.kind == "PASS" and r.plate]
    near = [m for m in passes if plates and all(_misread(p, m) for p in plates)]
    near = [m for m in near if any(same_plate(p, m) for p in plates)] or near
    return near[0] if near and all(same_plate(near[0], m) for m in near) else None


def _squares(img: Image) -> Iterator[tuple[int, int, Image]]:
    """The lower part of the vehicle in squares the text detector takes unshrunk, and where each
    starts. They overlap by a plate's width, a quarter of the truck's at most."""
    h, w = img.shape[:2]
    lap = min(w // 4, DET_MAX_SIDE // 2)

    def starts(a: int, b: int) -> list[int]:
        return [*range(a, max(b - DET_MAX_SIDE, a), DET_MAX_SIDE - lap), max(b - DET_MAX_SIDE, a)]

    for y in starts(round(h * PLATES_FROM), h):
        for x in starts(0, w):
            yield x, y, img[y : y + DET_MAX_SIDE, x : x + DET_MAX_SIDE]


def _lines(
    img: Image,
    detector: PlateDetector,
    ocr: PlateOcr,
    cfg: AnprConfig,
    found: list[tuple[bool, FrameReading]],
) -> Iterator[None]:
    """Every text line that is a plate, into `found`, and whether no edge can have cut it. Unlike
    the gate's read_frame, which sees a plate from near: on a whole truck the signs are taller."""
    for x0, y0, square in _squares(img):
        boxes = detector.detect(square)
        yield
        for b in boxes:
            x, y, w, h = b.bbox
            crop = square[max(y, 0) : y + h, max(x, 0) : x + w]
            if b.conf < cfg.detector.conf or not plate_shaped(b) or crop.size == 0:
                continue
            row = number_row(crop)
            for part in (crop,) if row is None else (row, crop):
                text, conf = ocr.read(part)
                yield
                plate = normalize(text) if conf >= cfg.min_text_conf else None
                if plate and len(plate.number) >= MIN_DIGITS and plate.suffix:
                    box = PlateBox((x + x0, y + y0, w, h), b.conf)
                    whole = x > 0 and y > 0 and x + w < square.shape[1] and y + h < square.shape[0]
                    found.append((whole, FrameReading(plate, conf, text, box)))
                    break


def plates_in(readings: Sequence[Reading]) -> list[Car]:
    """The plates surely read, one car each: read twice, or the only plate of its window. One a
    character away from a plate read as often is a misread of it, or nobody knows which is right."""
    groups: list[list[Reading]] = []
    for r in readings:
        mine = next((g for g in groups if _alike(r[1].plate, g[0][1].plate)), None)
        if mine is None:
            groups.append([r])
        else:
            mine.append(r)
    cars = []
    for g in groups:
        window, key = g[0][0], g[0][1].plate.key
        alone = not any(r[0] == window for o in groups if o is not g for r in o)
        others = [o for o in groups if o is not g and len(o) >= len(g)]
        if len(g) < ENOUGH and not alone or any(_near(key, o[0][1].plate.key) for o in others):
            continue
        spelt = [r[1].plate.display for r in g]
        plate = max(spelt, key=lambda p: (spelt.count(p), len(p)))
        _, best, img = max((r for r in g if r[1].plate.display == plate), key=lambda r: r[1].conf)
        cars.append(Car(plate, img, best.box, window, sure=len(g) >= ENOUGH, reads=len(g)))
    return cars


def _alike(a: Plate, b: Plate) -> bool:
    """The same plate, or one of them cut short."""
    if (a.region, a.number) != (b.region, b.number):
        return False
    cut = a.suffix.startswith(b.suffix) or b.suffix.startswith(a.suffix)
    return cut or same_plate(a.display, b.display)


def _misread(a: str, b: str) -> bool:
    """The same plate, one of them cut short or read one character wrong."""
    x, y = normalize(a), normalize(b)
    if x is None or y is None:
        return same_plate(a, b)
    return _alike(x, y) or _near(x.key, y.key)


def _near(a: str, b: str) -> bool:
    """One character changed, missing or too many."""
    if len(a) == len(b):
        return sum(x != y for x, y in zip(a, b, strict=True)) <= 1
    short, long = sorted((a, b), key=len)
    return any(long[:i] + long[i + 1 :] == short for i in range(len(long)))


def _written(path: Path) -> float | None:
    try:
        return path.stat().st_mtime
    except OSError:  # the disk limit took it
        return None


def listing(
    folder: Path, now: datetime, segment_s: int, without: Container[Path] = ()
) -> list[Piece]:
    """A camera's recording files in time order."""
    files = []
    for path in folder.glob("*.mp4"):
        if path in without or (written := _written(path)) is None:
            continue
        start = piece_start(path)  # one after now: written while the PC's clock was wrong
        if start is not None and start <= now.timestamp():
            files.append((start, written, path))
    files.sort()
    starts = [f[0] for f in files[1:]]
    out = []
    for i, (start, written, path) in enumerate(files):
        end = max(start, min(written, starts[i]) if i < len(starts) else written)
        whole = i < len(starts) or now.timestamp() - written > segment_s
        out.append(Piece(path, _utc(start), _utc(end), whole))
    return out


def _utc(t: float) -> datetime:
    return datetime.fromtimestamp(t, ZoneInfo("UTC"))


class EvidenceWorker:
    def __init__(
        self,
        cfg: Settings,
        sessions: async_sessionmaker[AsyncSession],
        detector: PlateDetector,
        ocr: PlateOcr,
        claude: ClaudeReader | None,
        photos: EventPhotos,
        clock: Clock,
        looker: Callable[[], Looker],
    ) -> None:
        self.cfg, self.sessions, self.clock = cfg, sessions, clock
        self._load_looker = looker  # for each passing that needs it: rare, and its memory is freed
        self.detector, self.ocr, self.claude, self.photos = detector, ocr, claude, photos
        self._since: datetime | None = None  # older footage nobody asked about; None: not loaded
        self._done: dict[str, list[Span]] = {}
        self._read: set[Path] = set()  # since the start of this worker
        self._old: dict[str, float] = {}  # "camera/file" read under a later clock -> its mtime
        self._at: datetime | None = None  # the step before
        self._behind = False  # as logged
        self._failed: dict[str, int] = {}  # "camera/file" -> how often it raised
        self._stretches: dict[tuple[str, bool], _Stretch] = {}  # per camera, fresh or not
        self._taken: dict[str, set[uuid.UUID]] = {}  # rows a vehicle of the camera already has
        self._told: dict[str, datetime | None] = {}  # RECORDING_MISSING rows stored
        self._waited: dict[uuid.UUID, datetime] = {}  # open passes, since when they hold us up
        self._ways: set[str] = set()  # cameras whose way of scanning is logged

    async def run(self) -> None:
        """Until the switch goes off."""
        while await self._switched_on():
            if not await self.step():
                await self.clock.sleep(EVERY_S)

    async def _switched_on(self) -> bool:
        async with self.sessions() as s:
            return await repo.event_log_on(s)

    async def step(self) -> bool:
        """One file, and the rows that wait for no more; False: no file was ready."""
        now = self.clock.now()
        async with self.sessions() as s, s.begin():
            await self._load(s, now)
            alive = await s.scalar(select(SyncState.value).where(SyncState.key == ALIVE))
            still = await s.scalar(select(SyncState.value).where(SyncState.key == STILL))
            cams = {cam.code: lane for lane, cam in await repo.anpr_setup(s) if cam.recording}
            await self._clock_back(s, now)
        if alive is None:
            return False
        folder = Path(self.cfg.recording.dir or "")
        self._old = {n: t for n, t in self._old.items() if _written(folder / n) == t}
        old, segment_s = {folder / n for n in self._old}, self.cfg.recording.segment_s
        files = {
            cam: await asyncio.to_thread(listing, folder / cam, now, segment_s, old) for cam in cams
        }
        self._forget(files)
        off = await self._off(files, now)
        known = min(datetime.fromisoformat(alive), now) - LATE
        since = {cam: now for cam in cams}  # a recorder of before STILL says nothing
        for loop, at in json.loads(still or "{}").items():
            for cam, lane in cams.items():
                if f"pass:{loop}" in _loops(self._portal(lane)):
                    since[cam] = min(since[cam], datetime.fromisoformat(at) - NEAR)
        unread = [
            (cam, i, p)
            for cam, pieces in files.items()
            for i, p in enumerate(pieces)
            if p.whole and not self._is_done(cam, p)
            and p.end > (self._since or now)
            and not any(a <= p.start and p.end <= b for a, b in off)
        ]  # fmt: skip
        self._tell_behind(now - min((p.end for *_, p in unread), default=now), len(unread))
        todo = [
            (cam, i)
            for cam, i, p in unread
            if p.end <= known and (p.end < since[cam] or now - p.end >= WAITS)
        ]
        if todo:
            cam, i, fresh = self._pick(files, todo, now)
            try:
                await self._file(cam, files[cam], i, fresh, cams)
            except Exception as e:
                await self._raised(cam, files[cam][i], e)
        else:
            await self._stopped(files, cams, now)
        await self._close(files, cams)
        await self._missing(files)
        return bool(todo)

    def _tell_behind(self, by: timedelta, files: int) -> None:
        if (behind := by > BEHIND) == self._behind:
            return
        self._behind = behind
        if behind:
            log.info("evidence: %d minutes behind, %d files", by.total_seconds() // 60, files)
        else:
            log.info("evidence: caught up")

    async def _clock_back(self, s: AsyncSession, now: datetime) -> None:
        """The PC's clock was set back: what is done after now was done at another time, and the
        same hours come again with new files. The files read then are left out for good: they would
        lie between the new ones, and their vehicles would be taken for those of now."""
        before, self._at = self._at, now
        ends = {cam: max(b for _, b in spans) for cam, spans in self._done.items() if spans}
        if max(before or now, *ends.values(), now) <= now + JUMP:
            return
        folder, ever = Path(self.cfg.recording.dir or ""), now + timedelta(days=36500)
        for cam in self._done:
            segment_s = self.cfg.recording.segment_s
            for p in await asyncio.to_thread(listing, folder / cam, ever, segment_s):
                written = _written(p.path)
                if p.end > now and self._is_done(cam, p) and written is not None:
                    self._old[f"{cam}/{p.path.name}"] = written
            self._done[cam] = [(a, min(b, now)) for a, b in self._done[cam] if a < now]
        self._read = {p for p in self._read if (piece_start(p) or 0) <= now.timestamp()}
        self._stretches, self._since = {}, min(self._since or now, now)
        await self._save(s)
        log.warning("evidence: the PC's clock was set back, reading on from %s", now.isoformat())

    async def _off(self, files: dict[str, list[Piece]], now: datetime) -> list[Span]:
        """When the recorder's switch was off, as far back as the files go: such a row is written
        when it is switched on again, so its id is no older than what it covers."""
        first = min((p.start for pieces in files.values() for p in pieces), default=now)
        q = select(SiteEvent.at, SiteEvent.until).where(SiteEvent.id >= _id_at(now - first))
        async with self.sessions() as s:
            off = await s.execute(q.where(SiteEvent.source_id.like("off:%")))
            return [(a, b or a) for a, b in off]

    async def _raised(self, cam: str, piece: Piece, e: Exception) -> None:
        """The file is tried once more, then passed over. A database that is away costs no try."""
        self._stretches = {k: s for k, s in self._stretches.items() if k[0] != cam}
        self._since, self._done, self._taken = None, {}, {}  # done in memory only is not done
        self._read.discard(piece.path)
        if isinstance(e, ConnectionError | TimeoutError) or (
            isinstance(e, DBAPIError) and _away(e)
        ):
            raise e
        async with self.sessions() as s, s.begin():
            await self._load(s, self.clock.now())
            name = f"{cam}/{piece.path.name}"
            tries = self._failed[name] = self._failed.get(name, 0) + 1
            if tries >= TRIES:
                self._mark(cam, piece.start, piece.end)
            await self._save(s)
        given_up = ", given up" if tries >= TRIES else ""
        log.warning("evidence %s: %s%s", piece.path.name, type(e).__name__, given_up)

    def _good(self, cam: str, pieces: Iterable[Piece]) -> list[Piece]:
        """Without the files given up."""
        return [p for p in pieces if self._failed.get(f"{cam}/{p.path.name}", 0) < TRIES]

    # --- which file ----------------------------------------------------------------------------

    async def _load(self, s: AsyncSession, now: datetime) -> None:
        if self._since is not None:
            return
        if value := await s.scalar(select(SyncState.value).where(SyncState.key == UNTIL)):
            kept = json.loads(value)
            self._since = datetime.fromisoformat(kept["since"])
            self._failed, self._old = kept.get("failed", {}), kept.get("old", {})
            taken = kept.get("taken", {}).items()
            self._taken = {cam: {uuid.UUID(i) for i in ids} for cam, ids in taken}
            for cam, spans in kept["done"].items():
                ends = [[datetime.fromisoformat(t) for t in span] for span in spans]
                self._done[cam] = [(a, b) for a, b in ends]
            return
        # a DEVICE row may tell of an outage long before the recorder's first day
        q = select(SiteEvent.at).where(SiteEvent.code != "DEVICE").order_by(SiteEvent.id).limit(1)
        self._since = await s.scalar(q) or now
        await self._save(s)

    async def _save(self, s: AsyncSession) -> None:
        assert self._since is not None
        done = {
            cam: [[a.isoformat(), b.isoformat()] for a, b in spans]
            for cam, spans in self._done.items()
        }
        kept: dict[str, Any] = {"since": self._since.isoformat(), "done": done}
        if self._failed:
            kept["failed"] = self._failed
        if self._old:
            kept["old"] = self._old
        since = _id_at(ROWS)
        taken = {cam: sorted(str(i) for i in ids if i >= since) for cam, ids in self._taken.items()}
        if any(taken.values()):
            kept["taken"] = taken
        await s.merge(SyncState(key=UNTIL, value=json.dumps(kept)))

    def _forget(self, files: dict[str, list[Piece]]) -> None:
        """What was done of files that are gone."""
        self._read &= {p.path for pieces in files.values() for p in pieces}
        names = {f"{cam}/{p.path.name}" for cam, pieces in files.items() for p in pieces}
        self._failed = {name: n for name, n in self._failed.items() if name in names}
        for cam, pieces in files.items():
            if pieces and cam in self._done:
                self._done[cam] = [s for s in self._done[cam] if s[1] > pieces[0].start]

    def _is_done(self, cam: str, p: Piece) -> bool:
        return p.path in self._read or any(
            a <= p.start + JOINED and p.end <= b + JOINED for a, b in self._done.get(cam, ())
        )

    def _mark(self, cam: str, a: datetime, b: datetime) -> None:
        spans: list[Span] = []
        for x, y in sorted([*self._done.get(cam, ()), (a, max(a, b))]):
            if spans and x <= spans[-1][1] + JOINED:
                spans[-1] = spans[-1][0], max(spans[-1][1], y)
            else:
                spans.append((x, y))
        self._done[cam] = spans

    @staticmethod
    def _pick(
        files: dict[str, list[Piece]], todo: list[tuple[str, int]], now: datetime
    ) -> tuple[str, int, bool]:
        """The oldest of the last FRESH; without one, the newest block's oldest."""

        def start(at: tuple[str, int]) -> datetime:
            return files[at[0]][at[1]].start

        def block(at: tuple[str, int]) -> tuple[int, str, datetime]:
            return -int(start(at).timestamp() // SLOT_S), at[0], start(at)

        if fresh := [at for at in todo if files[at[0]][at[1]].end > now - FRESH]:
            return *min(fresh, key=start), True
        return *min(todo, key=block), False

    # --- one file ------------------------------------------------------------------------------

    async def _file(
        self, cam: str, pieces: list[Piece], i: int, fresh: bool, cams: dict[str, str]
    ) -> None:
        piece, before = pieces[i], pieces[i - 1] if i else None
        stretch = next(
            (s for (code, _), s in self._stretches.items()
             if code == cam and before and s.last == before.path),
            None,
        )  # fmt: skip
        if stretch is None:
            stretch = self._stretches[cam, fresh] = _Stretch(self._begins(cam, before, piece))
            for lead in self._good(cam, pieces[:i]):
                if lead.end > piece.start - LEAD:
                    await self._feed(cam, stretch, lead)
        found = await self._feed(cam, stretch, piece)
        self._read.add(piece.path)
        await self._handle_all(cam, cams, pieces, stretch, found)
        after = pieces[i + 1] if i + 1 < len(pieces) else None
        if after and self._is_done(cam, after):
            # its stretch took only what ended in it; the road after our last one may show there
            found = await self._feed(cam, stretch, after) if self._good(cam, [after]) else []
            own = [f for f in found if f.end <= after.start]
            await self._handle_all(cam, cams, pieces, stretch, own)
            self._mark(cam, stretch.own, after.start)
            await self._close({cam: pieces}, cams)
            self._stretches = {k: s for k, s in self._stretches.items() if s is not stretch}
        else:
            settled = stretch.finder.settled or stretch.own
            # a road not seen for hours holds nothing up: only a vehicle in view then is lost
            self._mark(cam, stretch.own, min(piece.end, max(settled, piece.end - FRESH)))
        async with self.sessions() as s, s.begin():
            await self._save(s)

    def _begins(self, cam: str, before: Piece | None, piece: Piece) -> datetime:
        """Where the stretch before this one ended, when it ended inside the file before."""
        ends = [b for _, b in self._done.get(cam, ()) if b <= piece.start or b < piece.end]
        end = max(ends, default=None)
        if end is None or (before is not None and end < before.start):
            return piece.start
        if end <= piece.start and before is not None and not self._is_done(cam, before):
            return piece.start
        return end

    async def _feed(self, cam: str, stretch: _Stretch, piece: Piece) -> list[Found]:
        """What the finder is sure of after this file."""
        shots, every = await small_pictures(piece.path, self._gate_idle)
        if shots and cam not in self._ways:
            self._ways.add(cam)
            how = "every picture decoded" if every is None else f"key frames {every:.1f} s apart"
            log.info("evidence %s: %s", cam, how)
        found = await asyncio.to_thread(self._look_through, stretch, shots)
        stretch.last = piece.path
        coarse = every is not None and every > COARSE_S
        found = _tidy(found, stretch.prev if coarse else None, coarse)
        old = (stretch.at or piece.end) - 2 * GIVE_UP
        stretch.seen = [s for s in stretch.seen if s[1] > old]
        stretch.blind = [f for f in stretch.blind if f.end > old]
        if stretch.knows is not None:
            stretch.knows = max(stretch.knows, old)
        for f in found:
            if isinstance(f, Blind):
                stretch.blind.append(f)
            else:
                stretch.seen.append((f.start, f.end))
                stretch.prev = f
        if (why := stretch.why_blind()) != stretch.unseeing:
            stretch.unseeing, at = why, stretch.at or piece.end
            log.info("evidence %s: %s, %s", cam, BLIND[why], at.isoformat())
        return found

    @staticmethod
    def _look_through(stretch: _Stretch, shots: Timed) -> list[Found]:
        found: list[Found] = []
        for at, small in shots:
            if stretch.at and 0 <= (at - stretch.at).total_seconds() < APART_S:
                continue
            found += stretch.finder.feed(at, small)
            stretch.at, stretch.knows = at, stretch.knows or at
        return found

    async def _stopped(
        self, files: dict[str, list[Piece]], cams: dict[str, str], now: datetime
    ) -> None:
        """A recording that stopped GIVE_UP ago: what was in view then is told."""
        for key, stretch in list(self._stretches.items()):
            pieces = files.get(key[0]) or []
            if not pieces or pieces[-1].path != stretch.last or now - pieces[-1].end < GIVE_UP:
                continue
            finder = copy.copy(stretch.finder)  # end() forgets the road, which the photo needs
            found = _tidy(stretch.finder.end(), None, False)
            try:
                await self._handle_all(key[0], cams, pieces, stretch, found, finder.box)
            except Exception as e:
                await self._raised(key[0], pieces[-1], e)
                return
            self._mark(key[0], stretch.own, pieces[-1].end)
            async with self.sessions() as s, s.begin():
                await self._save(s)
            del self._stretches[key]

    # --- one vehicle ---------------------------------------------------------------------------

    async def _handle_all(
        self,
        cam: str,
        cams: dict[str, str],
        pieces: list[Piece],
        stretch: _Stretch,
        found: Iterable[Found],
        box: Callable[[Small], Box | None] | None = None,
    ) -> None:
        for f in found:
            if not isinstance(f, Sighting) or f.end <= stretch.own:
                continue
            if any(a < f.end <= b for a, b in self._done.get(cam, ())):
                continue
            await self._vehicle(cam, cams, pieces, f, stretch, box or stretch.finder.box)

    async def _vehicle(
        self,
        cam: str,
        cams: dict[str, str],
        pieces: list[Piece],
        s: Sighting,
        stretch: _Stretch,
        box: Callable[[Small], Box | None],
    ) -> None:
        cars = await self._look(self._good(cam, pieces), s, box)
        portal = self._portal(cams[cam])
        rows = await self._passings(cam, cams, portal, s)
        if len(cars) == 1:
            cars = [await self._ask_about(cars[0], merge(rows, s, cars[0].plate))]
        else:  # the row with a car's own plate or tag is that car's
            cars.sort(key=lambda c: not _names(merge(rows, s, c.plate), c.plate))
        ids: set[uuid.UUID] = set()
        for n, car in enumerate(cars):
            # the way was seen of the vehicle in the sighting's own window
            one = replace(s, direction=None) if len(cars) > 1 and car.window else s
            row = merge(rows, one, car.plate, car.sure)
            event = row or _row(
                "PASSAGE", f"pass:cam:{cam}:{s.start.isoformat()}{f':{n}' if n else ''}",
                s.start, {}, until=s.end,
            )  # fmt: skip
            photo = await self._has_photo(event.id)
            if not photo and car.img is not None:
                photo = await self._keep(event.id, car.img)
            ids.add(event.id)
            if n == len(cars) - 1:  # together: a sighting done again finds its rows again
                self._mark(cam, stretch.own, s.end)
                self._taken.setdefault(cam, set()).update(ids)
            try:
                async with self.sessions() as db, db.begin():
                    said = await self._write(db, event, row is None, one, car, photo, portal)
                    await self._save(db)
                log.info(
                    "evidence %s: event %s, %s to %s, way %s, %d pictures, %d equal reads, %s",
                    cam, event.id, s.start.isoformat(), s.end.isoformat(), one.direction,
                    car.pictures, car.reads, said,
                )  # fmt: skip
            except DBAPIError as e:
                if not _refused(e):
                    raise
                log.warning("evidence %s: a passing refused by the database", cam)
            rows = [r for r in rows if r.id != event.id]

    async def _look(
        self, pieces: list[Piece], s: Sighting, box: Callable[[Small], Box | None]
    ) -> list[Car]:
        """The plates in the sighting's windows; without one, its best picture while it was there:
        a window may lie before it came or after it had gone, with only people in it."""
        windows: list[Window] = [(s.read_from, s.read_to), *([s.also] if s.also else [])]
        readings: list[Reading] = []
        looked = 0

        async def shots(window: Window, most: int) -> list[Image]:
            near = [p.path for p in pieces if p.start <= window[1] and window[0] <= p.end + JOINED]
            return await best_shots(near, window, box, most, self._gate_idle)

        for n, window in enumerate(windows):
            for img in await shots(window, PICTURES // len(windows)):
                looked += 1
                if (read := await self._read_picture(img)) is None:
                    continue
                readings.append((n, read, img))
                same = [r for r in readings if r[0] == n and _alike(r[1].plate, read.plate)]
                if len(same) >= ENOUGH:
                    break
        if cars := plates_in(readings):
            return [replace(c, pictures=looked) for c in cars]
        there = [(max(a, s.start), min(b, s.end)) for a, b in windows]
        first = s.start, min(s.end, s.start + SHOWN) + A_PICTURE
        for window in (*(w for w in there if w[0] < w[1]), first):
            if best := await shots(window, 1):
                return [Car(None, best[0], pictures=looked)]
        return [Car(None, None, pictures=looked)]

    async def _read_picture(self, img: Image) -> FrameReading | None:
        """Its surest plate, one no edge cut before others."""
        found: list[tuple[bool, FrameReading]] = []

        def work() -> Iterator[None]:
            try:
                yield from _lines(img, self.detector, self.ocr, self.cfg.anpr, found)
            except Exception as e:  # a picture without a plate; the type only
                log.warning("evidence: a picture not read: %s", type(e).__name__)

        await in_slices(work(), self._gate_idle)
        best = max(found, key=lambda f: (f[0], f[1].conf), default=None)
        return best[1] if best else None

    async def _gate_idle(self) -> None:
        """Neither reading nor decoding while a pass is open: the gate needs the processor. BUSY at
        most, for each. One left open for a day is no pass."""
        while True:
            async with self.sessions() as s:
                q = select(Attempt.id).where(Attempt.ended_at.is_(None))
                q = q.where(Attempt.id >= _id_at(HORIZON))
                now, open_ = self.clock.now(), set(await s.scalars(q))
            self._waited = {a: min(self._waited.get(a, now), now) for a in open_}
            if all(now - since >= BUSY for since in self._waited.values()):
                return
            await self.clock.sleep(1)

    async def _ask_about(self, car: Car, row: SiteEvent | None) -> Car:
        """Claude, once: nothing was read, or the truck's tag says another plate."""
        if car.img is None:
            return car
        if car.plate is None:
            plate = await self._ask(car.img)
            return replace(car, plate=plate, by="claude", sure=False) if plate else car
        tag = row.data.get("tag_plate") if row else None
        if tag is None or car.box is None or same_plate(car.plate, tag):
            return car
        plate = await self._ask(close_up(car.img, car.box))
        if plate is None:
            return car
        if same_plate(plate, car.plate):
            return replace(car, sure=True)
        if car.sure and not _misread(plate, tag):
            return car  # a third plate proves nothing against two equal reads
        return replace(car, plate=plate, by="claude", sure=False)

    async def _ask(self, img: Image) -> str | None:
        if self.claude is None:
            return None
        today = self.clock.now().astimezone(ZoneInfo(self.cfg.site.timezone)).date().isoformat()
        async with self.sessions() as s, s.begin():
            value = await s.scalar(select(SyncState.value).where(SyncState.key == ASKED))
            day, _, count = (value or "").partition(" ")
            asked = int(count) if day == today else 0
            if asked >= CLAUDE_A_DAY:
                return None
            await s.merge(SyncState(key=ASKED, value=f"{today} {asked + 1}"))
        try:
            said = await self.claude.read(img)
        except Exception as e:  # the type only: a message could carry the key
            log.warning("evidence: Claude failed: %s", type(e).__name__)
            return None
        return said[0].display if said else None

    async def _has_photo(self, event_id: uuid.UUID) -> bool:
        """The cloud takes one of a kind; stored before a stop, it is the same picture."""
        async with self.sessions() as s:
            q = select(EventPhoto.photo_id).where(EventPhoto.event_id == event_id)
            return await s.scalar(q.where(EventPhoto.kind == "plate").limit(1)) is not None

    async def _keep(self, event_id: uuid.UUID, img: Image) -> bool:
        photo: list[bytes] = []
        await in_slices(webp(img, photo), self._gate_idle)
        return await self.photos.store(event_id, "plate", photo[0])

    # --- its row -------------------------------------------------------------------------------

    def _portal(self, lane: str) -> list[LaneConfig]:
        """The lanes on the lane's loop, and those that move the same barriers."""
        io = next((ln.io for ln in self.cfg.lanes if ln.id == lane), None)
        return [
            ln for ln in self.cfg.lanes
            if io and ln.io.module == io.module
            and (ln.io.loop_input == io.loop_input or ln.io.barrier_coils == io.barrier_coils)
        ]  # fmt: skip

    async def _passings(
        self, cam: str, cams: dict[str, str], portal: list[LaneConfig], s: Sighting
    ) -> list[SiteEvent]:
        """The portal's PASSAGE rows near that time which no vehicle of this camera has."""
        lanes = {ln.id for ln in portal}
        theirs = [f"pass:cam:{code}:" for code, lane in cams.items() if lane in lanes]
        loops = tuple(_loops(portal))
        since = _id_at(self.clock.now() - s.start + HORIZON)
        async with self.sessions() as db:
            q = select(SiteEvent).where(SiteEvent.code == "PASSAGE", SiteEvent.id >= since)
            rows = list(await db.scalars(q.where(SiteEvent.at <= s.end + NEAR)))
        out = []
        for r in rows:
            own = r.source_id.startswith(f"pass:cam:{cam}:")
            here = r.source_id.startswith((*loops, *theirs))
            if here and (_overlap(r, s) or not own) and r.id not in self._taken.get(cam, ()):
                out.append(r)
        return out

    async def _write(
        self,
        db: AsyncSession,
        event: SiteEvent,
        new: bool,
        s: Sighting,
        car: Car,
        photo: bool,
        portal: list[LaneConfig],
    ) -> str:
        """The row with what the camera saw, judged again (see the top of this file). Its verdict
        before and after."""
        if new:
            row = event
        else:
            q = select(SiteEvent).where(SiteEvent.id == event.id).with_for_update()
            if (locked := await db.scalar(q.execution_options(populate_existing=True))) is None:
                return "its row is gone"
            row = locked
        d = {
            "direction": None, "seen_by": [], "process": None, "opened_by": None, "reason": None,
            "allowed": False, "plate": None, "plate_by": None, "tag_plate": None,
            "photo_note": None,
        } | row.data  # fmt: skip
        before = _said(d)
        d.pop("checking", None)
        if d["reason"] in ("NO_VEHICLE", "MOTORCYCLE", "NOT_SEEN"):  # there was one after all
            d["process"], d["reason"] = "NO", None
        d["seen_by"] = [k for k in ("loop", "camera", "tag") if k == "camera" or k in d["seen_by"]]
        by_camera = row.source_id.startswith("pass:cam:")
        if not by_camera and await self._unsure(db, row):
            row.at, row.until = s.start, s.end
        a, loose = await self._around(db, row, d["direction"] or s.direction, portal)
        marks = [d["plate"], d["tag_plate"], *(r.plate for r in a.raises if r.kind == "PASS")]
        said = car.plate is not None and any(m and _misread(car.plate, m) for m in marks)
        exact = car.plate is not None and any(m and same_plate(car.plate, m) for m in marks)
        weak = (said and not exact) or (not said and not car.sure and d["process"] == "YES")
        if d["plate"] is None and car.plate is not None and not weak:
            d["plate"], d["plate_by"] = car.plate, car.by
        if d["photo_note"] != "OK":
            read = d["plate"] is not None or car.plate is not None
            d["photo_note"] = "NO_PLATE" if not read else "OK" if photo else None
        v = Vehicle(
            row.at, row.until or row.at, frozenset(d["seen_by"]), d["plate"], d["tag_plate"],
            s.turned_back, "tag" if "tag" in d["seen_by"] and not d["tag_plate"] else None,
        )  # fmt: skip
        named = _named((car.plate, d["plate"], d["tag_plate"]), a) if by_camera else None
        if named:  # a misread is not stored: judged with the pass's plate, so it takes that pass
            v = replace(v, plate=named)
        verdict = judge(v, a)
        if d["process"] is None or by_camera:
            d["process"], d["opened_by"] = verdict.process, verdict.opened_by
            d["reason"], d["allowed"] = verdict.reason, verdict.allowed
            visit = verdict.visit_id if named else row.visit_id
            used = named and row.visit_id is None and any(_may_be(r, named) for r in loose)
            if verdict.process == "YES" and (visit is None or used):
                # no plate named one pass, or a later vehicle may have had it already
                visit = None
                d["process"], d["reason"], d["allowed"] = "UNKNOWN", "CAMERA_ONLY", False
        else:
            visit = row.visit_id or (verdict.visit_id if d["process"] == "YES" else None)
            if d["process"] == "NO" and verdict.process != "NO":
                # YES: a pass the recorder did not know of when it judged
                d["process"], d["reason"] = "UNKNOWN", verdict.reason or "EDGE_GAP"
            elif (d["process"], verdict.reason) == ("YES", "PLATE_DIFFERS"):
                d["process"], d["reason"] = "UNKNOWN", verdict.reason  # the visit stays its own
                d["allowed"] = False
        d["direction"] = d["direction"] or s.direction or verdict.direction
        way = [ln.id for ln in portal if ln.direction == d["direction"]]
        lane = row.lane or (way[0] if len(way) == 1 else None)
        if new:
            row.data, row.lane, row.visit_id = d, lane, visit
            await _store(db, [row])
        elif (d, lane, visit) != (row.data, row.lane, row.visit_id):
            row.data, row.lane, row.visit_id = d, lane, visit
            _again(row)
        return f"{before} -> {_said(d)}"

    async def _unsure(self, db: AsyncSession, row: SiteEvent) -> bool:
        """The loop could not be trusted: its times are not used (design 5.2)."""
        q = select(SiteEvent.data).where(SiteEvent.source_id == row.source_id.removeprefix("pass:"))
        return bool((await db.scalar(q) or {}).get("unsure"))

    async def _around(
        self, db: AsyncSession, row: SiteEvent, way: str | None, portal: list[LaneConfig]
    ) -> tuple[Around, list[SiteEvent]]:
        """As the recorder judges (events.py), from the rows it stored; and the later vehicles that
        had a pass nobody knows which."""
        v = Vehicle(row.at, row.until or row.at, frozenset(row.data.get("seen_by") or ()))
        lanes, loops = {ln.id for ln in portal}, tuple(_loops(portal))
        since = _id_at(self.clock.now() - v.start + HORIZON)
        q = select(SiteEvent).where(SiteEvent.id >= since, SiteEvent.id != row.id)
        rows_q = q.where(SiteEvent.code.in_(("BARRIER", "SYSTEM", "PASSAGE")))
        rows_q = rows_q.where(SiteEvent.at.between(v.start - HORIZON, v.end + REVERSED))
        rows = list(await db.scalars(rows_q.order_by(SiteEvent.at.desc()).limit(JUDGE_ROWS)))
        cut = len(rows) == JUDGE_ROWS and v.start - CARRIED < rows[-1].at + LINGERS
        # judged late: a pass that a later vehicle has is not this one's
        later = q.where(SiteEvent.code == "PASSAGE", SiteEvent.at > v.start)
        # the same visit the other way is the truck leaving again
        after = [
            r for r in await db.scalars(later.where(SiteEvent.at <= v.end + CARRIED))
            if not way or r.data.get("direction") in (None, way)
        ]  # fmt: skip
        gone = {r.visit_id for r in after if r.visit_id is not None}

        def here(r: SiteEvent) -> bool:
            if r.code == "PASSAGE" and r.source_id.startswith("pass:loop:"):
                return r.source_id.startswith(loops)
            if r.code == "PASSAGE":
                return r.lane is None or r.lane in lanes
            return r.code == "SYSTEM" or (r.lane in lanes and r.visit_id not in gone)

        rows = sorted(filter(here, rows), key=lambda r: r.at)
        held = False
        for r in rows:
            if r.code == "BARRIER" and r.data.get("why") == "EMERGENCY" and r.at <= v.end:
                held = r.data.get("action") == "open" or (held and r.at > v.start)
        plates = await trucks(db, rows)
        loose = [
            r for r in after if r.visit_id is None and r.data.get("process") == "YES" and here(r)
        ]  # fmt: skip
        return around(rows, v, plates, emergency=held, edge_gap=cut), loose

    # --- rows no vehicle came for --------------------------------------------------------------

    async def _close(self, files: dict[str, list[Piece]], cams: dict[str, str]) -> None:
        """The loop's passings without a vehicle in the recording, or without a recording."""
        now = self.clock.now()
        waiting = SiteEvent.data["photo_note"].astext == "WAITING"
        no = SiteEvent.data["process"].astext == "NO"
        not_seen = SiteEvent.data["reason"].astext == "NOT_SEEN"
        q = select(SiteEvent).where(SiteEvent.code == "PASSAGE", SiteEvent.id >= _id_at(ROWS))
        q = q.where(SiteEvent.source_id.like("pass:loop:%"), waiting | no | not_seen)
        async with self.sessions() as s:
            rows = list(await s.scalars(q))
        for r in rows:
            watching = [
                cam for cam, lane in cams.items()
                if r.source_id.startswith(tuple(_loops(self._portal(lane))))
            ]  # fmt: skip
            if any(cam not in files for cam in watching):
                continue
            note, said = self._outcome(r, files, watching, now)
            checking = bool(r.data.get("checking"))
            if isinstance(said, list):
                said = await self._who(watching[0], files, r, said) if checking else None
            elif said == "VEHICLE" or (said == "NOT_SEEN" and not checking):
                said = None  # NO stays, or it was judged before
            if note and (r.data.get("photo_note") == "WAITING" or checking) or said:
                await self._close_one(r.id, note, said)

    async def _who(
        self, cam: str, files: dict[str, list[Piece]], r: SiteEvent, blind: list[Blind]
    ) -> Said:
        """What the pictures of UNCLEAR spans show: a truck in one of them is enough."""
        if any(f.reason != "UNCLEAR" for f in blind):
            return "NOT_SEEN"
        good, looks = self._good(cam, files[cam]), list[tuple[Shares, float]]()

        def work() -> Iterator[None]:
            spent, looker = 0.0, None
            for at, changed in _choose(blind, r.at, r.until or r.at):
                if spent > LOOK_S:  # a busy PC: the pictures so far do not say enough
                    looks.clear()
                    return
                near = [p.path for p in good if p.start <= at <= p.end + JOINED]
                shot: list[Image] = []
                yield from picture_at(near, at, shot)
                if not shot:
                    continue
                began = time.monotonic()
                looker = looker or self._load_looker()
                looks.append((looker.look(shot[0]), changed))
                spent += time.monotonic() - began
                if is_vehicle(looks[-1][0]):
                    return
                yield

        try:
            await in_slices(work(), self._gate_idle)
        except DBAPIError:  # the idle check's: the database is away
            raise
        except Exception as e:  # no model, a broken file: nothing is sure
            log.warning("evidence: a passing not looked at: %s", type(e).__name__)
            return "NOT_SEEN"
        found = who(looks)
        log.info("evidence: event %s, %d pictures looked at, %s", r.id, len(looks), found)
        if found is None:
            return "NOT_SEEN"
        return "NO_VEHICLE" if found == "PERSON" else found

    def _outcome(
        self, r: SiteEvent, files: dict[str, list[Piece]], watching: list[str], now: datetime
    ) -> tuple[str | None, Said | list[Blind] | None]:
        """What its photo note becomes (None: wait on), and what was there (None: not judged)."""
        a, b = r.at - NEAR, (r.until or r.at) + NEAR
        for (cam, _), stretch in self._stretches.items():
            if cam not in watching or stretch.own > r.at:
                continue
            said = stretch.what(a, b)
            read = all(self._is_done(cam, p) for p in files.get(cam, ()) if p.start <= b <= p.end)
            if said is not None and read:
                # two cameras on a gate may see different sides of it
                return "NO_PLATE", said if len(watching) == 1 else None
        if now - (r.until or r.at) < GIVE_UP:
            return None, None
        there = [
            (cam, p) for cam in watching for p in files.get(cam, ())
            if p.start <= (r.until or r.at) and r.at <= p.end
        ]  # fmt: skip
        if not there:
            return "NO_RECORDING", "NOT_SEEN"
        if all(self._is_done(cam, p) for cam, p in there):
            return "NO_PLATE", "NOT_SEEN"
        return None, None

    async def _close_one(self, event_id: uuid.UUID, note: str | None, said: Said | None) -> None:
        async with self.sessions() as s, s.begin():
            q = select(SiteEvent).where(SiteEvent.id == event_id).with_for_update()
            if (row := await s.scalar(q)) is None:
                return
            d = dict(row.data)
            if note and d.get("photo_note") == "WAITING":
                # the gate itself read its plate: only its photo is missing
                d["photo_note"] = None if note == "NO_PLATE" and d.get("plate") else note
            d.pop("checking", None)
            before, seen_by = _said(d), d.get("seen_by") or []
            open_ = d.get("process") == "NO" or d.get("reason") == "NOT_SEEN"
            if said == "VEHICLE" and "camera" not in seen_by:
                d["seen_by"] = [*seen_by, "camera"]
            elif said and said != "VEHICLE" and open_ and "camera" not in seen_by:
                # a plate or a tag was read: a truck was there, and did not pass
                turned = said == "NO_VEHICLE" and set(seen_by) - {"loop"}
                d["process"], d["reason"] = "UNKNOWN", "TURNED_BACK" if turned else said
                if d["reason"] != row.data.get("reason"):
                    log.info("evidence: event %s, %s -> %s", row.id, before, _said(d))
            if d != row.data:
                row.data = d
                _again(row)

    async def _missing(self, files: dict[str, list[Piece]]) -> None:
        """A SYSTEM row for each time without a recording."""
        # shortcut: a camera that never recorded a file has none; its rows still say NO_RECORDING
        now, rows = self.clock.now(), []
        for cam, pieces in files.items():
            starts: list[datetime | None] = [p.start for p in pieces]
            for p, back in zip(pieces, [*starts[1:], None], strict=False):
                if (back or now) - p.end <= (HOLE if back else GIVE_UP):
                    continue
                source = f"rec:{cam}:{p.path.stem}"
                if p.end < (self._since or now) or self._told.get(source, p.start) == back:
                    continue
                self._told[source] = back
                data = {"what": "RECORDING_MISSING", "count": 1}
                rows.append(_row("SYSTEM", source, p.end, data, until=back))
        if rows:
            async with self.sessions() as s, s.begin():
                await _store(s, rows)


def _choose(blind: Sequence[Blind], a: datetime, b: datetime) -> list[tuple[datetime, float]]:
    """The pictures with the most to see, of a to b if there are any, not all of one moment."""
    looks = [look for f in blind for look in f.looks]
    own = [look for look in looks if a - OWN <= look[0] <= b + OWN]
    chosen: list[tuple[datetime, float]] = []
    for look in sorted(own or looks, key=lambda x: -x[1]):
        if all(abs(look[0] - c[0]) >= LOOKS_APART for c in chosen):
            chosen.append(look)
    return chosen[:MOST_LOOKS]


def _names(row: SiteEvent | None, plate: str | None) -> bool:
    marks = (row.data.get("plate"), row.data.get("tag_plate")) if row else ()
    return bool(plate) and any(m and same_plate(plate or "", m) for m in marks)


def _overlap(r: SiteEvent, s: Sighting) -> bool:
    return r.at <= s.end and s.start <= (r.until or r.at)


def _may_be(row: SiteEvent, plate: str) -> bool:
    """Nothing read of the row's vehicle says it is not the truck of that plate."""
    marks = (row.data.get("plate"), row.data.get("tag_plate"))
    return all(m is None or _misread(m, plate) for m in marks)


def _said(d: dict[str, Any]) -> str:
    """A row's verdict, for the log."""
    return " ".join(w for w in (d.get("process"), d.get("reason")) if w) or "none"


def _loops(portal: Iterable[LaneConfig]) -> set[str]:
    """How the source of a loop passing of the portal starts."""
    return {f"pass:{_loop_name((ln.io.module, ln.io.loop_input))}" for ln in portal}


def _away(e: DBAPIError) -> bool:
    """The connection, not the data or the query: no answer, or SQLSTATE 08, 53, 57."""
    state = getattr(e.orig, "sqlstate", None)
    return e.connection_invalidated or state is None or str(state)[:2] in ("08", "53", "57")


def _again(row: SiteEvent) -> None:
    """Changed: to be sent again."""
    row.revision += 1
    row.sent_at = row.result = None


def _tidy(found: list[Found], prev: Sighting | None, coarse: bool) -> list[Found]:
    """A truck that stood there through a pause in the recording is one, and with coarse pictures
    two close together have no way: theirs may be each other's."""
    gaps = [f for f in found if isinstance(f, Blind) and f.reason == "GAP"]
    out: list[Found] = []
    last = prev
    for f in found:
        if not isinstance(f, Sighting):
            out.append(f)
            continue
        there = last in out if last else False
        if last and there and _same_truck(last, f, gaps):
            f = _joined(last, f)
            out.remove(last)
        elif last and coarse and f.start - last.end < CLOSE:
            if there:
                out[out.index(last)] = _no_way(last)
            f = _no_way(f)
        out.append(f)
        last = f
    return out


def _same_truck(a: Sighting, b: Sighting, gaps: Iterable[Blind]) -> bool:
    if a.direction and b.direction:
        return False
    return any(
        abs(g.start - a.end) <= CLOSE
        and abs(b.start - g.end) <= CLOSE
        and g.end - g.start <= PAUSED
        for g in gaps
    )


def _joined(a: Sighting, b: Sighting) -> Sighting:
    way: Way | None = a.direction or b.direction
    front, tail = (a.read_from, a.read_to), b.also or (b.read_from, b.read_to)
    main, other = (tail, front) if way == "OUT" else (front, tail)
    return Sighting(a.start, b.end, way, *main, False, True, other)


def _no_way(s: Sighting) -> Sighting:
    other = (s.start - BEFORE, s.start) if s.direction == "OUT" else (s.end, s.end + AFTER)
    return replace(s, direction=None, also=s.also or other)


async def serve(cfg: Settings, sessions: async_sessionmaker[AsyncSession], base: Path) -> None:
    """Beside the recorder, until cancelled: whatever fails here is logged and tried again. The
    models (relative to `base`) are loaded only while the switch is on."""
    if not cfg.recording.dir:
        return
    warned = False
    while True:
        try:
            async with sessions() as s:
                on = await repo.event_log_on(s)
            if cfg.recording.mode == "terus":
                if on:
                    await _work(cfg, sessions, base)
            elif on and not warned:
                log.warning(
                    "event_log is on, but recording.mode is %s: passings get no plate, photo or"
                    " way from the recording. Set SPBE_RECORDING__MODE=terus and restart"
                    " spbe-rekam.", cfg.recording.mode,
                )  # fmt: skip
            warned = on
        except Exception as e:  # where and the type only: a message could carry a plate
            at = traceback.extract_tb(e.__traceback__)[-1]
            log.warning(
                "evidence stopped: %s (%s:%s)", type(e).__name__, Path(at.filename).name, at.lineno
            )
        await asyncio.sleep(AGAIN_S)


async def _work(cfg: Settings, sessions: async_sessionmaker[AsyncSession], base: Path) -> None:
    """Until the switch goes off; the models are freed with this call."""
    onnx.THREADS = 1  # this process only: a gate read that starts keeps a core
    cv2.setNumThreads(0)  # none beside the caller
    detector, ocr = await asyncio.to_thread(load_anpr, cfg.anpr, base)
    claude, clock = build_claude_reader(cfg.anpr.claude), SystemClock()
    photos = EventPhotos(cfg.cctv, sessions, clock)
    models = (base / cfg.anpr.detector.model).parent

    def looker() -> Looker:
        return RoadUsers(models)

    await EvidenceWorker(cfg, sessions, detector, ocr, claude, photos, clock, looker).run()

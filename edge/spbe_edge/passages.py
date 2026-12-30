"""Did a vehicle go through the gate's process, and how was the barrier opened for it.

Pure: no database, clock or bus. When in doubt a value is UNKNOWN, never an accusation."""

import re
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal
from uuid import UUID

from spbe_edge.vision.anpr.plate_rules import lookalike_keys, normalize

CLOSE_BEHIND = timedelta(seconds=5)


@dataclass(frozen=True)
class Raise:
    """Our app sent the barrier up."""

    at: datetime
    kind: Literal["PASS", "HAND"]
    confirmed: bool  # the relay said open, at its first try or a later one
    plate: str | None = None  # the truck the pass was for; None: not known
    allowed: bool = False
    visit_id: UUID | None = None
    lane: str | None = None


@dataclass(frozen=True)
class Vehicle:
    start: datetime
    end: datetime
    seen_by: frozenset[str]  # loop, camera, tag
    plate: str | None = None  # what the camera read
    tag_plate: str | None = None  # the truck its tag is registered to
    turned_back: bool = False
    tag_id: str | None = None  # its tag, any id that Around.prev_marks also uses


@dataclass(frozen=True)
class Around:
    prev_end: datetime | None = None  # when the vehicle before it had gone
    raises: tuple[Raise, ...] = ()  # prev_end to the vehicle's end, plus unused passes (10 min)
    emergency: bool = False
    arm_may_be_up: bool = False
    edge_gap: bool = False
    camera_trusted: bool = False
    prev_marks: frozenset[str] = frozenset()  # plates and tag ids of the vehicle before it
    reversed_for_it: bool = False  # the barrier went up again as it came: the last truck, maybe


@dataclass(frozen=True)
class Verdict:
    process: str
    opened_by: str
    reason: str | None = None
    allowed: bool = False
    visit_id: UUID | None = None
    direction: str | None = None


def same_plate(a: str, b: str) -> bool:
    x, y = normalize(a), normalize(b)
    if x is None or y is None:
        bare = re.sub(r"[^A-Z0-9]", "", a.upper())
        return bool(bare) and bare == re.sub(r"[^A-Z0-9]", "", b.upper())
    return x.key == y.key or y.key in lookalike_keys(x)


def judge(v: Vehicle, a: Around) -> Verdict:
    raises = _until(v, a.raises)
    opened_by, opened_reason = _opened_by(raises, a)
    if a.edge_gap:
        return Verdict("UNKNOWN", "UNKNOWN", "EDGE_GAP")
    if v.turned_back:
        return Verdict("UNKNOWN", opened_by, "TURNED_BACK")

    if any(r.kind == "PASS" for r in raises):
        ours, sure = _ours(v, raises)
        if not ours:
            return Verdict("UNKNOWN", opened_by, "PLATE_DIFFERS")
        directions = {_direction(r.lane) for r in ours}
        return Verdict(
            "YES",
            opened_by,
            None if any(r.confirmed for r in ours) else "RAISE_UNCONFIRMED",
            any(r.allowed for r in ours) if sure else all(r.allowed for r in ours),
            ours[-1].visit_id if sure else None,
            _direction(ours[-1].lane) if sure or len(directions) == 1 else None,
        )

    close = a.prev_end is not None and v.start - a.prev_end < CLOSE_BEHIND
    if (close or a.reversed_for_it) and not _own_mark(v, a.prev_marks):
        return Verdict("UNKNOWN", opened_by, "CLOSE_BEHIND")
    if v.seen_by == {"camera"} and not a.camera_trusted:
        return Verdict("UNKNOWN", opened_by, "CAMERA_ONLY")
    return Verdict("NO", opened_by, opened_reason)


def used_up(v: Vehicle, raises: Iterable[Raise]) -> list[Raise]:
    """The raises of the one pass a vehicle judged YES uses up: its own, or the oldest if no plate
    or tag says which."""
    ours, _ = _ours(v, _until(v, raises))
    return [r for r in ours if _pass(r) == _pass(ours[0])]


def _until(v: Vehicle, raises: Iterable[Raise]) -> list[Raise]:
    """Oldest first; one after the vehicle had gone is the next one's."""
    return sorted((r for r in raises if r.at <= v.end), key=lambda r: r.at)


def _pass(r: Raise) -> tuple[UUID | None, str | None]:
    return r.visit_id, r.plate


def _ours(v: Vehicle, raises: list[Raise]) -> tuple[list[Raise], bool]:
    """The passes that can be this vehicle's, and whether they are surely one and the same."""
    seen = [p for p in (v.plate, v.tag_plate) if p]
    ours = [
        r
        for r in raises
        if r.kind == "PASS" and all(r.plate is None or same_plate(r.plate, p) for p in seen)
    ]
    if seen and (named := [r for r in ours if r.plate is not None]):
        return [r for r in named if _pass(r) == _pass(named[-1])], True
    return ours, len({_pass(r) for r in ours}) == 1


def _own_mark(v: Vehicle, prev: frozenset[str]) -> bool:
    if v.tag_id is not None and v.tag_plate is None and v.tag_id not in prev:
        return True
    plates = [p for p in (v.plate, v.tag_plate) if p and normalize(p)]
    return any(not any(same_plate(p, m) for m in prev) for p in plates)


def _opened_by(raises: list[Raise], a: Around) -> tuple[str, str | None]:
    confirmed = {r.kind for r in raises if r.confirmed}
    if "PASS" in confirmed:
        return "PASS", None
    if a.emergency:
        return "EMERGENCY", None
    if "HAND" in confirmed:
        return "HAND", None
    if raises:
        return "UNKNOWN", "RAISE_UNCONFIRMED"
    if a.arm_may_be_up:
        return "UNKNOWN", "ARM_MAY_BE_UP"
    return "NOT_APP", None


def _direction(lane: str | None) -> str | None:
    # shortcut: from the lane id (IN-1, OUT-1); pass lane.direction if ids change
    head = (lane or "").split("-")[0]
    return head if head in ("IN", "OUT") else None

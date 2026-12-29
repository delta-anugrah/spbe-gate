"""Did a vehicle go through the gate's process, and how was the barrier opened for it.

Pure: no database, clock or bus. When in doubt a value is UNKNOWN, never an accusation."""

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
    confirmed: bool
    plate: str | None = None
    allowed: bool = False
    visit_id: UUID | None = None
    lane: str | None = None


@dataclass(frozen=True)
class Vehicle:
    start: datetime
    end: datetime
    seen_by: frozenset[str]  # loop, camera, tag
    plate: str | None = None
    tag_plate: str | None = None
    turned_back: bool = False


@dataclass(frozen=True)
class Around:
    prev_end: datetime | None = None
    raises: tuple[Raise, ...] = ()  # those since the vehicle before it
    emergency: bool = False
    arm_may_be_up: bool = False
    edge_gap: bool = False
    camera_trusted: bool = False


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
        return a.upper().split() == b.upper().split()
    return x.key == y.key or y.key in lookalike_keys(x)


def judge(v: Vehicle, a: Around) -> Verdict:
    opened_by, opened_reason = _opened_by(a)
    if a.edge_gap:
        return Verdict("UNKNOWN", "UNKNOWN", "EDGE_GAP")
    if v.turned_back:
        return Verdict("UNKNOWN", opened_by, "TURNED_BACK")

    passes = [r for r in a.raises if r.kind == "PASS"]
    if passes:
        seen = [p for p in (v.plate, v.tag_plate) if p]
        ours = [r for r in passes if all(r.plate is None or same_plate(r.plate, p) for p in seen)]
        if not ours:
            return Verdict("UNKNOWN", opened_by, "PLATE_DIFFERS")
        last = max(ours, key=lambda r: r.at)
        return Verdict(
            "YES",
            opened_by,
            None if any(r.confirmed for r in passes) else "RAISE_UNCONFIRMED",
            any(r.allowed for r in ours),
            last.visit_id,
            _direction(last.lane),
        )

    own_mark = v.plate or v.tag_plate or "tag" in v.seen_by
    if a.prev_end is not None and v.start - a.prev_end < CLOSE_BEHIND and not own_mark:
        return Verdict("UNKNOWN", opened_by, "CLOSE_BEHIND")
    if v.seen_by == {"camera"} and not a.camera_trusted:
        return Verdict("UNKNOWN", opened_by, "CAMERA_ONLY")
    return Verdict("NO", opened_by, opened_reason)


def _opened_by(a: Around) -> tuple[str, str | None]:
    confirmed = {r.kind for r in a.raises if r.confirmed}
    if "PASS" in confirmed:
        return "PASS", None
    if a.emergency:
        return "EMERGENCY", None
    if "HAND" in confirmed:
        return "HAND", None
    if a.raises:
        return "UNKNOWN", "RAISE_UNCONFIRMED"
    if a.arm_may_be_up:
        return "UNKNOWN", "ARM_MAY_BE_UP"
    return "NOT_APP", None


def _direction(lane: str | None) -> str | None:
    # shortcut: from the lane id (IN-1, OUT-1); pass lane.direction if ids change
    head = (lane or "").split("-")[0]
    return head if head in ("IN", "OUT") else None

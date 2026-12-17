"""One lane used both ways (SPEC-EDGE §4.7): lanes IN and OUT on the same barrier portal form a
gate, and one vehicle goes through it at a time, the first read first. Bookkeeping only, no I/O:
the lane controllers ask it and act on the answer."""

import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import TYPE_CHECKING

from spbe_edge.config import LaneConfig

if TYPE_CHECKING:
    from spbe_edge.orchestrator.controller import LaneController

WAIT_FRESH = timedelta(seconds=5)  # a waiting tag read this recently starts its pass on a free gate
WAIT_KEPT = timedelta(seconds=30)  # a waiting tag not read again this long has gone away
THROUGH_MAX = 6  # crossread windows: a vehicle just through, still read, is one again after this


def portal(lane: LaneConfig) -> tuple[str, tuple[int, ...]]:
    """Lanes with the same key raise the same barriers (config allows nothing else to overlap)."""
    return lane.io.module, tuple(lane.io.barrier_coils)


@dataclass
class Through:
    """A vehicle whose pass just ended on a lane, and when its tag was last read."""

    lane: str
    epc: str | None
    vehicle: uuid.UUID | None
    seen: datetime
    ended: datetime  # when its pass ended: kept THROUGH_MAX windows at most, however often read

    def names(self, epc: str, vehicle: uuid.UUID | None) -> bool:
        return epc == self.epc or (vehicle is not None and vehicle == self.vehicle)


class Gate:
    def __init__(self, lanes: list["LaneController"]) -> None:
        self.lanes = lanes
        self.holder: LaneController | None = None  # the lane with a pass in progress
        self.occupied: set[str] = set()  # the lanes whose loop input reads a vehicle
        self.loop_lane: LaneController | None = None  # whose vehicle is on the loop
        self.through: list[Through] = []
        self.unknown = False  # the loop reads occupied only because the IO module is unreadable

    @property
    def shared(self) -> bool:
        return len(self.lanes) > 1

    def busy_for(self, lane: "LaneController") -> bool:
        """The other lane has a pass in progress, or its vehicle is still on the loop."""
        if not self.shared:
            return False
        if self.unknown and self.holder is not lane:
            return True  # the loop cannot be read: who is under the barrier is not known
        other_on_loop = bool(self.occupied) and self.loop_lane not in (None, lane)
        return self.holder not in (None, lane) or other_on_loop

    def claim(self, lane: "LaneController") -> bool:
        """The gate for `lane`'s pass, unless busy for it. Synchronous: two lanes never both get
        it. A vehicle already on the loop with no lane yet is this lane's."""
        if self.busy_for(lane):
            return False
        self.holder = lane
        if self.occupied and self.loop_lane is None:
            self.loop_lane = lane
        return True

    def release(self, lane: "LaneController") -> bool:
        """`lane` is idle again; True if that frees the gate for the other lane."""
        if self.holder is not lane:
            return False
        self.holder = None
        return True

    def loop(self, lane: str, occupied: bool) -> bool:
        """A lane's loop input as its IO reported it; True if the gate's loop changed. Two lanes
        reading one loop both report it: the first occupied and the last clear count."""
        before = bool(self.occupied)
        if occupied:
            self.occupied.add(lane)
        else:
            self.occupied.discard(lane)
        return bool(self.occupied) != before

    def passed(self, lane: str, epc: str | None, vehicle: uuid.UUID | None, now: datetime) -> None:
        """`lane`'s pass ended (passed, rejected or reset) for this vehicle. One known by neither
        tag nor vehicle (an unknown plate) is not noted: no read could name it, and keeping the
        other lane shut for it would stall a vehicle there for nothing."""
        if epc is not None or vehicle is not None:
            self.through.append(Through(lane, epc, vehicle, now, now))

    def cross_read(
        self, lane: "LaneController", epc: str, vehicle: uuid.UUID | None, window: timedelta
    ) -> bool:
        """A tag on `lane` of the vehicle going through the other lane, or of one through it that
        is still read now and then (within `window` of its last read): not a vehicle for `lane`.
        Any read of it keeps it in view, up to THROUGH_MAX windows after its pass: one parked by
        the antennas that long is a vehicle again."""
        if not self.shared:
            return False
        now = lane.clock.now()
        kept = window * THROUGH_MAX
        self.through = [t for t in self.through if now - t.seen < window and now - t.ended < kept]
        h = self.holder
        if h is not None and h is not lane and _carries(h, epc, vehicle):
            return True
        seen = [t for t in self.through if t.names(epc, vehicle)]
        for t in seen:
            t.seen = now
        return any(t.lane != lane.lane.id for t in seen)


def link(lanes: Iterable["LaneController"]) -> None:
    """The lanes on the same barriers into one gate each (start_lanes, the scenarios)."""
    groups: dict[tuple[str, tuple[int, ...]], list[LaneController]] = {}
    for c in lanes:
        groups.setdefault(portal(c.lane), []).append(c)
    for members in groups.values():
        gate = Gate(members)
        for c in members:
            c.gate = gate


def _carries(lane: "LaneController", epc: str, vehicle: uuid.UUID | None) -> bool:
    m = lane.machine
    known = {v.id for v in (m.vehicle, m.plate_vehicle) if v is not None}  # a plate-only pass too
    return epc == m.rfid_epc or (vehicle is not None and vehicle in known)

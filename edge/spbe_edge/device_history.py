"""When each device of the gate went down and came back (Perangkat's tab Riwayat Putus, Developer).

device_heartbeats gets one row per change, never per check: DOWN, UP, or REMOVED (taken off the
device list while down). A status is stored once it held for GRACE, stamped with the moment it was
first seen, so a blip or a restart's first seconds are no outage. Kept on the PC only: a site
without internet still knows which device failed."""

import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from spbe_edge.clock import Clock
from spbe_edge.db.models import DeviceHeartbeat

log = logging.getLogger(__name__)

POLL_S = 10
GRACE = timedelta(seconds=30)
KEEP = timedelta(days=90)
STATUS = {True: "UP", False: "DOWN", None: "REMOVED"}


@dataclass
class DeviceHistory:
    sessions: async_sessionmaker[AsyncSession]
    clock: Clock
    states: Callable[[], dict[str, bool]]  # "kind:code" -> up, as /health sees them
    stored: dict[str, str] | None = None  # each device's last row; None: not read yet
    # a status not stored yet, and when it was first seen
    pending: dict[str, tuple[str, datetime]] = field(default_factory=dict)

    async def run(self) -> None:
        while True:
            await self.safe_check()
            await self.clock.sleep(POLL_S)

    async def safe_check(self) -> None:
        try:
            await self.check()
        except Exception as e:  # the history never stops the gate; the next check tries again
            log.warning("device history not written: %s", type(e).__name__)

    async def check(self) -> None:
        if self.stored is None:
            self.stored = await self._last()
        now, states = self.clock.now(), self.states()
        changed: dict[str, tuple[str, datetime]] = {}
        for device in states.keys() | self._down():
            status = STATUS[states.get(device)]
            if status == self.stored.get(device, "UP"):
                self.pending.pop(device, None)
                continue
            first = self.pending.get(device)
            if first is None or first[0] != status:
                first = self.pending[device] = (status, now)
            if now - first[1] >= GRACE:
                changed[device] = first
        if changed:
            await self._store(changed, now)

    def _down(self) -> set[str]:
        return {device for device, status in (self.stored or {}).items() if status == "DOWN"}

    async def _last(self) -> dict[str, str]:
        hb = DeviceHeartbeat
        last = select(hb.device_id, hb.status).ext(distinct_on(hb.device_id))
        async with self.sessions() as s:
            rows = await s.execute(last.order_by(hb.device_id, hb.ts.desc()))
            return {device: status for device, status in rows}

    async def _store(self, changed: dict[str, tuple[str, datetime]], now: datetime) -> None:
        async with self.sessions() as s, s.begin():
            for device, (status, since) in changed.items():
                s.add(DeviceHeartbeat(device_id=device, status=status, ts=since))
            old = delete(DeviceHeartbeat).where(DeviceHeartbeat.ts < now - KEEP)
            # a device still down keeps its rows: its outage would vanish from the list
            await s.execute(old.where(DeviceHeartbeat.device_id.not_in(self._down())))
        for device, (status, since) in changed.items():
            log.info("device %s %s since %s", device, status, since.isoformat())
            self.pending.pop(device, None)
            if self.stored is not None:
                self.stored[device] = status

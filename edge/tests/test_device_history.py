"""Perangkat's tab Riwayat Putus: a device that goes down or comes back leaves one row."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from spbe_edge.clock import FakeClock
from spbe_edge.db import models as m
from spbe_edge.device_history import KEEP, DeviceHistory

Sessions = async_sessionmaker[AsyncSession]
START = datetime(2026, 12, 25, 3, 0, tzinfo=UTC)
RELAY = "io:relay-wifi"


class Site:
    """The devices as the edge sees them, and the job that writes their history."""

    def __init__(self, db: Sessions) -> None:
        self.db, self.clock, self.up = db, FakeClock(START), {RELAY: True}
        self.restart()

    def restart(self) -> None:
        self.job = DeviceHistory(self.db, self.clock, lambda: dict(self.up))

    async def wait(self, seconds: int) -> None:
        """Checks every 10 seconds, as run() does."""
        for _ in range(seconds // 10):
            await self.job.check()
            await self.clock.advance(10)

    async def rows(self) -> list[tuple[str, str, int]]:
        """(device, status, seconds after START), oldest first."""
        hb = m.DeviceHeartbeat
        async with self.db() as s:
            found = (await s.scalars(select(hb).order_by(hb.ts))).all()
        return [(r.device_id, r.status, int((r.ts - START).total_seconds())) for r in found]


async def test_an_outage_is_stamped_when_first_seen_and_a_device_that_works_leaves_no_row(
    db: Sessions,
) -> None:
    site = Site(db)
    await site.wait(60)
    assert await site.rows() == []

    site.up[RELAY] = False
    await site.wait(120)
    site.up[RELAY] = True
    await site.wait(60)

    assert await site.rows() == [(RELAY, "DOWN", 60), (RELAY, "UP", 180)]


async def test_a_blip_shorter_than_the_grace_is_not_an_outage(db: Sessions) -> None:
    site = Site(db)
    for up in (False, True, False, True):
        site.up[RELAY] = up
        await site.wait(20)

    assert await site.rows() == []


async def test_a_restart_goes_on_with_the_open_outage(db: Sessions) -> None:
    site = Site(db)
    site.up[RELAY] = False
    await site.wait(60)
    site.restart()
    site.up.clear()  # its rows are not loaded yet: not a removed device
    await site.wait(20)
    site.up[RELAY] = False
    await site.wait(60)
    assert await site.rows() == [(RELAY, "DOWN", 0)]

    site.up[RELAY] = True
    await site.wait(60)
    assert await site.rows() == [(RELAY, "DOWN", 0), (RELAY, "UP", 140)]


async def test_a_device_taken_off_the_list_while_down_ends_its_outage(db: Sessions) -> None:
    site = Site(db)
    site.up[RELAY] = False
    await site.wait(60)
    del site.up[RELAY]
    await site.wait(60)

    assert await site.rows() == [(RELAY, "DOWN", 0), (RELAY, "REMOVED", 60)]


async def test_a_new_row_deletes_those_past_the_keep_time_but_never_an_open_outage(
    db: Sessions,
) -> None:
    site = Site(db)
    async with db() as s, s.begin():
        for days in (1, -1):
            ts = START - KEEP - timedelta(days=days)
            s.add(m.DeviceHeartbeat(device_id=f"io:old{days}", status="UP", ts=ts))
        ts = START - KEEP - timedelta(days=2)
        s.add(m.DeviceHeartbeat(device_id="rfid:RFID-009", status="DOWN", ts=ts))
    site.up["rfid:RFID-009"] = False
    site.up[RELAY] = False
    await site.wait(60)

    assert [device for device, _, _ in await site.rows()] == ["rfid:RFID-009", "io:old-1", RELAY]


async def test_a_failed_write_is_tried_again_with_the_same_time(db: Sessions) -> None:
    site = Site(db)
    site.up[RELAY] = False
    await site.wait(20)

    def broken() -> AsyncSession:
        raise OSError("database away")

    site.job.sessions = broken  # type: ignore[assignment]
    await site.clock.advance(20)
    await site.job.safe_check()
    assert await site.rows() == []
    site.job.sessions = db
    await site.wait(10)

    assert await site.rows() == [(RELAY, "DOWN", 0)]

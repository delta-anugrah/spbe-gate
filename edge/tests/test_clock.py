"""The edge's time (SPEC-EDGE §4): the system clock, and a fake one tests and the simulator move."""

import asyncio
from datetime import UTC, datetime, timedelta

from spbe_edge.clock import FakeClock, SystemClock

T0 = datetime(2026, 11, 4, 3, 0, tzinfo=UTC)


def at(s: float) -> datetime:
    return T0 + timedelta(seconds=s)


async def test_the_system_clock_tells_utc_time() -> None:
    clock = SystemClock()
    await clock.sleep(0)

    assert clock.now().tzinfo is UTC


async def test_fake_time_stands_still_until_advanced() -> None:
    clock = FakeClock(T0)
    await asyncio.sleep(0.01)
    still = clock.now()
    await clock.advance(1.5)

    assert still == T0
    assert clock.now() == at(1.5)


async def test_sleepers_wake_in_deadline_order_each_at_its_own_time() -> None:
    clock = FakeClock(T0)
    woke: list[tuple[str, datetime]] = []

    async def nap(name: str, s: float) -> None:
        await clock.sleep(s)
        woke.append((name, clock.now()))

    naps = [asyncio.create_task(nap("late", 2)), asyncio.create_task(nap("soon", 0.5))]
    await clock.advance(1)
    first = list(woke)
    await clock.advance(1)
    await asyncio.gather(*naps)

    assert first == [("soon", at(0.5))]
    assert woke == [("soon", at(0.5)), ("late", at(2))]


async def test_a_ticker_wakes_once_per_interval() -> None:
    clock = FakeClock(T0)
    ticks: list[datetime] = []

    async def ticker() -> None:
        while True:
            await clock.sleep(0.1)
            ticks.append(clock.now())

    task = asyncio.create_task(ticker())
    await clock.advance(0.35)
    task.cancel()

    assert ticks == [at(0.1), at(0.2), at(0.3)]


async def test_a_cancelled_sleeper_does_not_stop_the_others() -> None:
    clock = FakeClock(T0)
    gone = asyncio.create_task(clock.sleep(1))
    kept = asyncio.create_task(clock.sleep(1))
    await asyncio.sleep(0)
    gone.cancel()
    await clock.advance(1)

    assert gone.cancelled()
    assert kept.done() and not kept.cancelled()


async def test_a_zero_sleep_only_yields() -> None:
    clock = FakeClock(T0)

    await asyncio.wait_for(clock.sleep(0), timeout=1)

    assert clock.now() == T0

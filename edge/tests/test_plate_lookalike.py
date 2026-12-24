"""The plate reader takes a W in the series letters for an H (pc-spbe-01, 2026-12-24: D 8600 FW read
FH, B 9732 UWY read UHY): a camera read of no registered plate counts as the one it looks like."""

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from test_api_lanes import CFG, SEED_DAY, SKID_TAG

from spbe_edge.bus import Bus
from spbe_edge.clock import FakeClock
from spbe_edge.db import models as m
from spbe_edge.db import repo
from spbe_edge.orchestrator.controller import LaneController
from spbe_edge.topics import AnprRead
from spbe_edge.vision.anpr.plate_rules import Plate, lookalike_keys

Sessions = async_sessionmaker[AsyncSession]


@pytest.mark.parametrize(
    ("plate", "keys"),
    [
        (Plate("D", "8600", "FH"), {"D8600FW"}),
        (Plate("B", "9732", "UWY"), {"B9732UHY"}),
        (Plate("D", "1", "HWA"), {"D1HHA", "D1WHA", "D1WWA"}),
        (Plate("H", "8600", "AB"), set()),  # H and W are both regions: never swapped
        (Plate("B", "9123", ""), set()),
    ],
)
def test_only_the_series_letters_swap(plate: Plate, keys: set[str]) -> None:
    assert lookalike_keys(plate) == keys


async def _rename(db: Sessions, old: str, plate: Plate) -> None:
    async with db() as s, s.begin():
        v = await repo.vehicle_by_plate_key(s, old)
        assert v is not None
        v.plate_key, v.plate_display = plate.key, plate.display


async def _reads(db: Sessions, plate: str, *, tag: bool) -> LaneController:
    cfg = CFG.model_copy(update={"site": CFG.site.model_copy(update={"enforcement": "block"})})
    clock = FakeClock(SEED_DAY)
    async with db() as s, s.begin():
        s.add(m.GateSetting(key="tag_check", enabled=True))
    c = LaneController(cfg.lanes[0], cfg, db, Bus(), clock)
    await c.arrive()
    if tag:
        await c.rfid(SKID_TAG)
    await c._anpr(
        AnprRead(ts=clock.now(), plate=plate, conf=0.9, raw_text=plate, attempt_id=c.attempt_id)
    )
    await clock.advance(20)
    await c.tick()
    return c


async def test_a_misread_w_is_the_tags_truck_and_shows_its_plate(db: Sessions) -> None:
    await _rename(db, "B9123KXA", Plate("B", "9123", "KWA"))

    c = await _reads(db, "B 9123 KHA", tag=True)

    snap = c.snapshot()
    assert c.machine.hold not in ("PLATE_RFID_MISMATCH", "VEHICLE_UNKNOWN")
    assert (snap.plate, snap.plate_source) == ("B 9123 KWA", "local")


async def test_a_misread_w_without_a_tag_names_the_truck_but_still_holds(db: Sessions) -> None:
    await _rename(db, "B9123KXA", Plate("B", "9123", "KWA"))

    c = await _reads(db, "B 9123 KHA", tag=False)

    assert (c.machine.hold, c.snapshot().plate) == ("RFID_MISSING", "B 9123 KWA")


async def test_with_both_plates_registered_the_read_stands(db: Sessions) -> None:
    await _rename(db, "B9123KXA", Plate("B", "9123", "KWA"))
    await _rename(db, "D8123ABC", Plate("B", "9123", "KHA"))  # another truck

    c = await _reads(db, "B 9123 KHA", tag=True)

    assert (c.machine.hold, c.snapshot().plate) == ("PLATE_RFID_MISMATCH", "B 9123 KHA")


async def test_two_lookalikes_name_nobody(db: Sessions) -> None:
    await _rename(db, "B9123KXA", Plate("B", "9123", "WHA"))
    await _rename(db, "D8123ABC", Plate("B", "9123", "HWA"))

    async with db() as s:
        assert await repo.vehicle_by_lookalike_plate(s, Plate("B", "9123", "HHA")) is None


async def test_a_typed_plate_is_never_swapped(db: Sessions) -> None:
    await _rename(db, "B9123KXA", Plate("B", "9123", "KWA"))
    c = await _reads(db, "X", tag=False)  # nothing read

    await c.plate(Plate("B", "9123", "KHA"), typed=True)

    assert c.machine.hold == "VEHICLE_UNKNOWN"

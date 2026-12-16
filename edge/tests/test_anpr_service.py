"""The lanes' plate read on the bus (SPEC-EDGE §5): one read per pass, as it starts identifying,
published for that pass."""

import asyncio
import uuid
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
from helpers import ListSource

from spbe_edge.bus import Bus
from spbe_edge.clock import FakeClock
from spbe_edge.config import load_config
from spbe_edge.devices.camera import CameraRegistry
from spbe_edge.topics import ANPR, STATE, LaneSnapshot
from spbe_edge.vision.anpr.base import PlateBox
from spbe_edge.vision.anpr.fakes import FakeDetector, FakeOcr
from spbe_edge.vision.anpr.service import AnprService

CFG = load_config(Path(__file__).parents[1] / "config.example.yaml")
T0 = datetime(2026, 11, 4, 3, 0, tzinfo=UTC)


def lane(state: str, attempt: uuid.UUID | None) -> LaneSnapshot:
    return LaneSnapshot(
        lane="IN-1",
        direction="IN",
        state=state,
        since=T0,
        attempt_id=attempt,
        flow=None,
        vehicle=None,
        rfid_epc=None,
        plate=None,
        document=None,
        crew=None,
        face=None,
        hold=None,
        can_allow=False,
        flags=[],
        barrier="closed",
        visit_id=None,
        voice_epoch="0" * 32,
    )


async def test_a_pass_gets_one_plate_read_as_it_starts_identifying() -> None:
    bus = Bus()
    camera = ListSource([np.full((120, 160, 3), i, np.uint8) for i in range(5)])
    detector = FakeDetector([PlateBox((10, 10, 100, 40), 0.9)])
    cameras = CameraRegistry(lambda _cfg: camera)
    service = AnprService(
        CFG, detector, FakeOcr([("B 9123 KXA", 0.95)]), cameras, bus, FakeClock(T0)
    )
    first, second = uuid.uuid4(), uuid.uuid4()
    with bus.subscribe("IN-1", ANPR) as reads:
        task = asyncio.create_task(service.run())
        await asyncio.sleep(0.05)  # subscribed to the lanes' state
        bus.publish("IN-1", STATE, lane("IDENTIFYING", first))
        bus.publish("IN-1", STATE, lane("IDENTIFYING", first))  # the same pass, shown again
        bus.publish("IN-1", STATE, lane("DOC_CHECK", first))
        read = await asyncio.wait_for(reads.get(), timeout=5)
        bus.publish("IN-1", STATE, lane("IDENTIFYING", second))
        next_read = await asyncio.wait_for(reads.get(), timeout=5)
        task.cancel()

    assert (read.plate, read.conf, read.attempt_id) == ("B 9123 KXA", 0.95, first)
    assert next_read.attempt_id == second
    assert reads.empty()

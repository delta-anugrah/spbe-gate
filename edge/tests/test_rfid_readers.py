"""The readers set on the Reader RFID page (SPEC-EDGE §3.3): the edge runs what rfid_readers and
rfid_antennas hold, follows their changes on reload(), and keeps each reader's recent reads."""

import asyncio
from datetime import UTC, datetime

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from spbe_edge.bus import Bus
from spbe_edge.clock import FakeClock
from spbe_edge.db import models as m
from spbe_edge.devices.rfid import hand_out
from spbe_edge.devices.rfid_readers import RfidReaders
from spbe_edge.devices.rfid_sim import SimRfidReader
from spbe_edge.topics import RFID

T0 = datetime(2026, 12, 15, 3, 0, tzinfo=UTC)
EPC, DESK_EPC = "E28011700000020A1B2C3D01", "E2806894000040AABBCCDD01"
Sessions = async_sessionmaker[AsyncSession]


async def _reader(db: Sessions, code: str = "RFID-001") -> m.RfidReader:
    """A sim reader: antenna 1 serves IN-1, antenna 4 is the registration desk."""
    async with db() as s:
        lane_in = await s.scalar(select(m.Lane.id).where(m.Lane.code == "IN-1"))
        reader = m.RfidReader(code=code, name="Gate", driver="sim", host="sim", port=1)
        s.add(reader)
        await s.flush()
        s.add_all(
            [
                m.RfidAntenna(reader_id=reader.id, antenna=1, lane_id=lane_in, min_rssi=-65),
                m.RfidAntenna(reader_id=reader.id, antenna=4, lane_id=None, min_rssi=-65),
            ]
        )
        await s.commit()
        return reader


def _sim(readers: RfidReaders, code: str = "RFID-001") -> SimRfidReader:
    sim = readers.sim(code)
    assert sim is not None
    return sim


async def test_a_lane_antenna_reaches_its_lane_and_the_desk_only_the_status(db: Sessions) -> None:
    await _reader(db)
    clock, bus = FakeClock(T0), Bus()
    readers = RfidReaders(db, bus, clock)
    with bus.subscribe("IN-1", RFID) as lane_in:
        await readers.reload()
        pump = asyncio.create_task(hand_out(readers.rules, bus, clock))
        await clock.advance(0.1)
        _sim(readers).inject(EPC, 1, -48)
        _sim(readers).inject(DESK_EPC, 4, -50)
        await clock.advance(1)
        pump.cancel()

        assert [lane_in.get_nowait().epc] == [EPC] and lane_in.empty()
    [status] = readers.status()
    assert (status.code, status.connected) == ("RFID-001", True)
    assert {(r.epc, r.antenna) for r in status.reads} == {(EPC, 1), (DESK_EPC, 4)}
    await readers.stop()


async def test_a_change_on_the_page_holds_after_reload(db: Sessions) -> None:
    reader = await _reader(db)
    clock, bus = FakeClock(T0), Bus()
    readers = RfidReaders(db, bus, clock)
    await readers.reload()
    first = _sim(readers)
    async with db() as s:
        lane_out = await s.scalar(select(m.Lane.id).where(m.Lane.code == "OUT-1"))
        await s.execute(
            update(m.RfidAntenna)
            .where(m.RfidAntenna.reader_id == reader.id, m.RfidAntenna.antenna == 1)
            .values(lane_id=lane_out)
        )
        await s.commit()

    await readers.reload()
    with bus.subscribe("OUT-1", RFID) as lane_out_reads:
        pump = asyncio.create_task(hand_out(readers.rules, bus, clock))
        await clock.advance(0.1)
        _sim(readers).inject(EPC, 1, -48)
        await clock.advance(1)
        pump.cancel()

        assert lane_out_reads.get_nowait().epc == EPC
    assert _sim(readers) is first  # same driver, host and port: the reader keeps running
    await readers.stop()


async def test_a_disabled_or_moved_reader_stops_or_starts_again(db: Sessions) -> None:
    reader = await _reader(db)
    readers = RfidReaders(db, Bus(), FakeClock(T0))
    await readers.reload()
    first = _sim(readers)

    async with db() as s:
        await s.execute(update(m.RfidReader).where(m.RfidReader.id == reader.id).values(port=2))
        await s.commit()
    await readers.reload()
    moved = _sim(readers)
    async with db() as s:
        await s.execute(
            update(m.RfidReader).where(m.RfidReader.id == reader.id).values(enabled=False)
        )
        await s.commit()
    await readers.reload()

    assert moved is not first
    assert readers.sim("RFID-001") is None and readers.status() == []
    await readers.stop()


async def test_a_changed_reader_setting_restarts_it(db: Sessions) -> None:
    reader = await _reader(db)
    readers = RfidReaders(db, Bus(), FakeClock(T0))
    await readers.reload()
    first = _sim(readers)

    async with db() as s:
        await s.execute(
            update(m.RfidReader).where(m.RfidReader.id == reader.id).values(power_dbm=20)
        )
        await s.commit()
    await readers.reload()
    running = readers.running("RFID-001")

    assert _sim(readers) is not first
    assert running is not None and running[0].power_dbm == 20
    await readers.stop()

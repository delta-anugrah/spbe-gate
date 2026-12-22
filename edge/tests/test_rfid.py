"""RFID at the gate (SPEC-EDGE §3.3): which lane a tag read counts for, and the readers' reads on
the bus. No reader hardware: the sim reader and a fake clock."""

import asyncio
from datetime import UTC, datetime, timedelta

from spbe_edge.bus import Bus
from spbe_edge.clock import FakeClock
from spbe_edge.devices.base import TagRead, rssi_strength
from spbe_edge.devices.rfid import Binding, TagRules, route
from spbe_edge.devices.rfid_sim import SimRfidReader
from spbe_edge.topics import RFID

# IN-1 on antenna 1, OUT-1 on antenna 2 of reader ur4-1, both min_rssi -65
LANES = {("ur4-1", 1): Binding("IN-1", -65), ("ur4-1", 2): Binding("OUT-1", -65)}
IN, OUT = 1, 2
T0 = datetime(2026, 11, 4, 3, 0, tzinfo=UTC)
EPC = "E28011700000020A1B2C3D01"


def at(s: float) -> datetime:
    return T0 + timedelta(seconds=s)


def read(antenna: int, rssi: float, s: float, epc: str = EPC) -> TagRead:
    return TagRead(epc, antenna, rssi, at(s), rssi_strength(rssi))


def rated(antenna: int, strength: int, s: float) -> TagRead:
    """A read of a reader that sends no RSSI (electron_tcp): only its strength."""
    return TagRead(EPC, antenna, None, at(s), strength)


def counted(*reads: TagRead, until: float) -> list[tuple[str, float]]:
    """The lane and time of each read that counts: offered as it comes, decided every 0.1 s, as
    route() does."""
    rules, pending, out = TagRules(LANES), list(reads), []
    for k in range(round(until * 10) + 1):
        now = at(k / 10)
        while pending and pending[0].ts <= now:
            rules.offer("ur4-1", pending.pop(0))
        out += [(t.lane, (t.read.ts - T0).total_seconds()) for t in rules.due(now)]
    return out


def test_a_read_counts_for_its_antennas_lane_once_no_rival_can_come() -> None:
    rules = TagRules(LANES)
    rules.offer("ur4-1", read(IN, -48, 0))

    assert rules.due(at(0.4)) == []
    assert [(t.lane, t.read) for t in rules.due(at(0.5))] == [("IN-1", read(IN, -48, 0))]
    assert rules.due(at(1)) == []


def test_weak_reads_and_reads_off_the_lanes_do_not_count() -> None:
    rules = TagRules(LANES)
    rules.offer("ur4-1", read(IN, -70, 0))  # below min_rssi
    rules.offer("ur4-1", read(3, -40, 0))  # an antenna no lane uses
    rules.offer("ur4-9", read(IN, -40, 0))  # an unknown reader

    assert rules.due(at(1)) == []


def test_a_lane_hears_a_tag_in_view_once_every_2_s() -> None:
    in_view = [read(IN, -48, k / 10) for k in range(31)]  # every 0.1 s for 3 s

    assert counted(*in_view, until=4) == [("IN-1", 0.0), ("IN-1", 2.0)]


def test_a_tag_on_two_lanes_within_500_ms_counts_for_the_stronger_read() -> None:
    assert counted(read(IN, -60, 0), read(OUT, -50, 0.3), until=1) == [("OUT-1", 0.3)]
    assert counted(read(IN, -50, 0), read(OUT, -60, 0.3), until=1) == [("IN-1", 0.0)]


def test_as_strong_on_two_lanes_counts_for_the_first_read() -> None:
    assert counted(read(IN, -55, 0), read(OUT, -55, 0.1), until=1) == [("IN-1", 0.0)]


def test_without_rssi_the_stronger_read_wins_and_min_rssi_does_not_apply() -> None:
    assert counted(rated(IN, 40, 0), rated(OUT, 90, 0.2), until=1) == [("OUT-1", 0.2)]
    assert counted(rated(IN, 90, 0), rated(OUT, 40, 0.2), until=1) == [("IN-1", 0.0)]
    assert counted(rated(IN, 5, 0), until=1) == [("IN-1", 0.0)]  # weak, yet no RSSI to drop it by


def test_strength_runs_from_minus_85_to_minus_45_dbm_and_is_clamped() -> None:
    assert [rssi_strength(r) for r in (-100, -85, -65, -45, -20)] == [0, 0, 50, 100, 100]


async def test_the_sim_reader_takes_a_strength_as_given() -> None:
    reader = SimRfidReader(FakeClock(T0))
    reader.inject(EPC, IN, -48, strength=7)
    reader.inject(EPC, IN, None)
    await reader.stop()

    assert [(r.rssi, r.strength) async for r in reader.reads()] == [(-48, 7), (None, 0)]


def test_reads_on_two_lanes_further_apart_count_for_both() -> None:
    got = counted(read(IN, -50, 0), read(OUT, -60, 0.6), until=2)

    assert got == [("IN-1", 0.0), ("OUT-1", 0.6)]


def test_other_tags_do_not_compete() -> None:
    other = "E2000000000000000000BEEF"
    got = counted(read(IN, -60, 0), read(OUT, -40, 0.1, epc=other), until=1)

    assert got == [("IN-1", 0.0), ("OUT-1", 0.1)]


async def test_the_sim_reader_reads_what_is_injected_until_stopped() -> None:
    clock = FakeClock(T0)
    reader = SimRfidReader(clock)
    await reader.start()
    reader.inject(EPC, IN, -48)
    await clock.advance(1)
    reader.inject(EPC, OUT, -52)
    await reader.stop()

    got = [r async for r in reader.reads()]

    assert got == [read(IN, -48, 0), read(OUT, -52, 1)]


async def test_reads_reach_the_bus_on_their_lane_once_decided() -> None:
    clock, bus = FakeClock(T0), Bus()
    reader = SimRfidReader(clock)
    with bus.subscribe("IN-1", RFID) as lane_in, bus.subscribe("OUT-1", RFID) as lane_out:
        pump = asyncio.create_task(route({"ur4-1": reader}, TagRules(LANES), bus, clock))
        await clock.advance(0.1)
        reader.inject(EPC, IN, -48)
        await clock.advance(0.4)
        early = lane_in.empty()
        await clock.advance(0.2)
        pump.cancel()

        got = lane_in.get_nowait()
        assert early
        assert (got.epc, got.antenna, got.rssi, got.strength, got.ts) == (EPC, IN, -48, 92, at(0.1))
        assert lane_in.empty() and lane_out.empty()


def test_rebound_antennas_count_for_their_new_lane() -> None:
    rules = TagRules(LANES)
    rules.rebind({("ur4-1", 1): Binding("OUT-1", -65)})  # the Reader RFID page moved antenna 1
    rules.offer("ur4-1", read(IN, -48, 0))
    rules.offer("ur4-1", read(OUT, -48, 0.1, epc="E2800000000000000000BEEF"))  # no lane any more

    assert [t.lane for t in rules.due(at(1))] == ["OUT-1"]

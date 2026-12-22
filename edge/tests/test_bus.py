"""The in-process bus (SPEC-EDGE §2): typed topics per lane; a retained one keeps its last value."""

import asyncio
from datetime import UTC, datetime
from typing import Any, cast

import pytest
from pydantic import BaseModel

from spbe_edge.bus import Bus, Topic
from spbe_edge.topics import LOOP, RFID, LoopState, RfidRead

T0 = datetime(2026, 11, 4, 3, 0, tzinfo=UTC)


class Snapshot(BaseModel):
    state: str


SNAPSHOT = Topic("snapshot", Snapshot, retained=True)  # retained, like `state`


def tag(epc: str = "E28011700000020A1B2C3D01") -> RfidRead:
    return RfidRead(ts=T0, epc=epc, antenna=1, rssi=-48, strength=92)


async def test_a_subscriber_gets_its_lane_and_topic_only() -> None:
    bus = Bus()
    with bus.subscribe("IN-1", RFID) as tags:
        bus.publish("IN-1", RFID, tag("A1"))
        bus.publish("OUT-1", RFID, tag("B2"))
        bus.publish("IN-1", LOOP, LoopState(ts=T0, state="occupied"))
        bus.publish("IN-1", RFID, tag("C3"))

        got = [tags.get_nowait().epc, tags.get_nowait().epc]

        assert got == ["A1", "C3"]
        assert tags.empty()


async def test_every_subscriber_gets_its_own_copy_of_the_stream() -> None:
    bus = Bus()
    read = tag()
    with bus.subscribe("IN-1", RFID) as one, bus.subscribe("IN-1", RFID) as two:
        bus.publish("IN-1", RFID, read)

        assert one.get_nowait() == two.get_nowait() == read


async def test_a_retained_topic_hands_its_last_value_to_a_new_subscriber() -> None:
    bus = Bus()
    bus.publish("IN-1", SNAPSHOT, Snapshot(state="IDENTIFYING"))
    bus.publish("IN-1", SNAPSHOT, Snapshot(state="DOC_CHECK"))

    with bus.subscribe("IN-1", SNAPSHOT) as late, bus.subscribe("OUT-1", SNAPSHOT) as other:
        assert late.get_nowait() == Snapshot(state="DOC_CHECK")
        assert late.empty()
        assert other.empty()


async def test_a_plain_topic_gives_a_new_subscriber_only_what_comes_next() -> None:
    bus = Bus()
    bus.publish("IN-1", RFID, tag("A1"))

    with bus.subscribe("IN-1", RFID) as tags:
        assert tags.empty()


async def test_a_payload_of_another_topic_is_refused() -> None:
    bus = Bus()
    wrong: BaseModel = LoopState(ts=T0, state="clear")

    with pytest.raises(TypeError):
        bus.publish("IN-1", RFID, cast(Any, wrong))  # past mypy, as untyped code would


async def test_a_closed_subscription_gets_nothing_more() -> None:
    bus = Bus()
    with bus.subscribe("IN-1", RFID) as tags:
        pass
    bus.publish("IN-1", RFID, tag())

    assert tags.empty()


async def test_the_bus_counts_what_its_subscribers_have_yet_to_read() -> None:
    bus = Bus()
    with bus.subscribe("IN-1", RFID) as one, bus.subscribe("OUT-1", RFID):
        bus.publish("IN-1", RFID, tag())
        bus.publish("OUT-1", RFID, tag())
        both = bus.pending()
        one.get_nowait()

        assert (both, bus.pending()) == (2, 1)


async def test_a_subscriber_reads_the_stream_as_it_comes() -> None:
    bus = Bus()
    with bus.subscribe("IN-1", LOOP) as loop:

        async def first_two() -> list[str]:
            got: list[str] = []
            async for event in loop:
                got.append(event.state)
                if len(got) == 2:
                    return got
            return got

        reader = asyncio.create_task(first_two())
        await asyncio.sleep(0)
        bus.publish("IN-1", LOOP, LoopState(ts=T0, state="occupied"))
        bus.publish("IN-1", LOOP, LoopState(ts=T0, state="clear"))

        assert await asyncio.wait_for(reader, timeout=1) == ["occupied", "clear"]

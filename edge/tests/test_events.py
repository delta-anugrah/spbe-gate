"""The gate event recorder (spbe_edge/events.py): every event once, each passing judged, and never
in the way of the lanes, the bus or the start."""

import ast
import asyncio
import json
import logging
import uuid
from collections.abc import AsyncIterator, Callable
from contextlib import AbstractAsyncContextManager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, cast

import pytest
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from spbe_edge import events
from spbe_edge.bus import Bus
from spbe_edge.clock import FakeClock
from spbe_edge.config import load_config
from spbe_edge.db import models as m
from spbe_edge.events import EventRecorder, around
from spbe_edge.passages import Vehicle, judge
from spbe_edge.sim import scenario
from spbe_edge.topics import (
    ALERT,
    ANPR,
    BARRIER_CMD,
    BARRIER_STATE,
    FACE,
    LOOP,
    RFID,
    STATE,
    Alert,
    AnprRead,
    BarrierCmd,
    BarrierState,
    FaceResult,
    LaneFace,
    LaneSnapshot,
    LoopState,
    RfidRead,
)

HERE = Path(__file__).parent
EXAMPLES = {e["code"]: e for e in json.loads((HERE / "fixtures/kejadian-v1.json").read_text())}
START = datetime(2026, 12, 29, 2, tzinfo=UTC)
BASE = load_config(HERE.parent / "config.example.yaml")
SHARED = {"barrier_coils": [1, 3], "close_coils": [2, 4], "loop_input": 0}
CFG = BASE.model_copy(  # the UJB gate: IN-1 and OUT-1 through one portal, over one loop
    update={
        "lanes": [
            ln.model_copy(update={"io": ln.io.model_copy(update=SHARED)}) for ln in BASE.lanes
        ]
    }
)
A_EPC, B_EPC = "E28011700000020A1B2C3D11", "E28011700000020A1B2C3D12"  # the seed's agent trucks
A, B = "D 8123 ABC", "D 8124 ABC"
UNKNOWN_EPC = "AAAA1111BBBB2222CCCC9F3A"
Sessions = async_sessionmaker[AsyncSession]


class Database:
    """The sessions, with the database away or hanging on demand."""

    def __init__(self, db: Sessions) -> None:
        self.db, self.down, self.hangs = db, False, False

    def __call__(self) -> AbstractAsyncContextManager[AsyncSession]:
        if self.down:
            raise OSError("no database")
        return _Hanging() if self.hangs else self.db()


class _Hanging:
    async def __aenter__(self) -> AsyncSession:
        await asyncio.Event().wait()
        raise AssertionError

    async def __aexit__(self, *_: object) -> None:
        pass


class Gate:
    def __init__(self, db: Sessions) -> None:
        self.db, self.database = db, Database(db)
        self.clock, self.bus = FakeClock(START), Bus()
        self.held: set[str] = set()  # lanes whose portal Palang Darurat holds up
        self.passed: list[m.SiteEvent] = []
        self.on_passed: Callable[[m.SiteEvent], None] = self.passed.append
        self.came: list[tuple[uuid.UUID, Callable[[], bool]]] = []  # the photo hook's calls
        self.on_came: Callable[[Callable[[], bool]], uuid.UUID | None] = self._came
        self.grabs: list[uuid.UUID | None] = []  # what came with each passing
        self.task: asyncio.Task[None] | None = None

    # --- the recorder --------------------------------------------------------------------------

    async def switch(self, on: bool) -> None:
        async with self.db() as s, s.begin():
            await s.merge(m.GateSetting(key="event_log", enabled=on))

    async def start(self, first: str | None = None) -> None:
        """`first`: the loop's first reading, said while the recorder still asks for its switch."""
        self.recorder = EventRecorder(
            CFG,
            cast(Sessions, self.database),
            self.bus,
            self.clock,
            lambda lane: lane in self.held,
            lambda idle: self.on_came(idle),
            self._passed,
        )
        self.task = asyncio.create_task(self.recorder.run())
        if first is not None:
            await asyncio.sleep(0)
            await self.loop(first)
        await self.idle()

    def _came(self, idle: Callable[[], bool]) -> uuid.UUID:
        self.came.append((uuid.uuid4(), idle))
        return self.came[-1][0]

    def _passed(self, row: m.SiteEvent, grab: uuid.UUID | None) -> None:
        self.grabs.append(grab)
        self.on_passed(row)

    async def stop(self) -> None:
        if self.task is not None:
            self.task.cancel()
            await asyncio.gather(self.task, return_exceptions=True)
            self.task = None

    def set_clock(self, seconds: float) -> None:
        """The PC's clock is put right: a running sleep lasts as long as before."""
        by = timedelta(seconds=seconds)
        self.clock._now += by
        self.clock._sleepers = [(at + by, n, wake) for at, n, wake in self.clock._sleepers]

    async def idle(self) -> None:
        """The recorder is back to sleep: its database work is real time, the clock is not."""
        for _ in range(5000):
            if any(not wake.done() for _, _, wake in self.clock._sleepers):
                return
            await asyncio.sleep(0.001)
        raise TimeoutError("the recorder did not finish its round")

    async def wait(self, seconds: float) -> None:
        for _ in range(int(seconds)):
            await self.clock.advance(1)
            await self.idle()

    # --- the gate ------------------------------------------------------------------------------

    async def say(self, topic: Any, payload: Any, lane: str = "IN-1") -> None:
        self.bus.publish(lane, topic, payload)
        await asyncio.sleep(0)
        await asyncio.sleep(0)

    async def loop(self, state: Any, *lanes: str) -> None:
        for lane in lanes or ("IN-1", "OUT-1"):
            await self.say(LOOP, LoopState(ts=self.clock.now(), state=state), lane)

    async def known(self) -> None:
        """The loop's first reading after the start: clear."""
        await self.loop("clear")

    async def drive(self, seconds: int = 5) -> None:
        await self.loop("occupied")
        await self.wait(seconds)
        await self.loop("clear")

    async def tag(self, epc: str, strength: int = 78, lane: str = "IN-1") -> None:
        read = RfidRead(ts=self.clock.now(), epc=epc, antenna=1, rssi=None, strength=strength)
        await self.say(RFID, read, lane)

    async def plate(self, plate: str, raw: str = "") -> None:
        read = AnprRead(ts=self.clock.now(), plate=plate, conf=0.9, raw_text=raw or plate)
        await self.say(ANPR, read)

    async def state(self, state: str, lane: str = "IN-1", **more: Any) -> None:
        shown: dict[str, Any] = dict.fromkeys(LaneSnapshot.model_fields)
        shown = {k: v for k, v in shown.items() if LaneSnapshot.model_fields[k].is_required()}
        shown |= {"lane": lane, "direction": "IN", "state": state, "can_allow": False}
        shown |= {"flags": [], "barrier": "closed", "voice_epoch": "x"} | more
        await self.say(STATE, LaneSnapshot(**shown), lane)

    async def moved(self, state: Any, lane: str = "IN-1") -> None:
        await self.say(BARRIER_STATE, BarrierState(ts=self.clock.now(), state=state), lane)

    async def alert(self, code: str, message: str = "") -> None:
        now = self.clock.now()
        await self.say(ALERT, Alert(ts=now, code=code, message=message, severity="critical"))

    async def write(self, type_: str, lane: str = "IN-1", **row: Any) -> None:
        async with self.db() as s, s.begin():
            lane_id = await s.scalar(select(m.Lane.id).where(m.Lane.code == lane))
            s.add(m.GateEvent(lane_id=lane_id, type=type_, ts=self.clock.now(), **row))

    async def cmd(self, action: Any = "open", lane: str = "IN-1", **payload: Any) -> None:
        """A pass's move: its row, then the command, as the orchestrator does."""
        row = {k: payload.pop(k) for k in ("attempt_id", "visit_id") if k in payload}
        await self.write(
            "BARRIER", lane, payload={"action": action, "basis": "AUTO"} | payload, **row
        )
        reason = "PASS_IN" if action == "open" else "LEFT"
        await self.say(BARRIER_CMD, BarrierCmd(action=action, reason=reason, which="left"), lane)

    async def pass_(self, plate: str, lane: str = "IN-1", basis: str = "AUTO") -> uuid.UUID:
        """A pass for the truck, its barrier raised; its visit."""
        visit = uuid.uuid4()
        async with self.db() as s, s.begin():
            truck = await s.scalar(select(m.Vehicle.id).where(m.Vehicle.plate_display == plate))
            lane_id = await s.scalar(select(m.Lane.id).where(m.Lane.code == lane))
            site_id = await s.scalar(select(m.Site.id))
            attempt = m.Attempt(lane_id=lane_id, started_at=self.clock.now(), vehicle_id=truck)
            s.add(attempt)
            await s.flush()
            s.add(
                m.Visit(
                    id=visit,
                    site_id=site_id,
                    flow="DISPATCH",
                    vehicle_id=truck,
                    in_attempt_id=attempt.id,
                    gate_in_at=self.clock.now(),
                    state="COMPLETED",
                )
            )
        await self.cmd(lane=lane, basis=basis, attempt_id=attempt.id, visit_id=visit)
        await self.moved("open", lane)
        return visit

    async def press(self, action: str = "open", result: str = "done", **more: Any) -> None:
        """A press on the tablet: the move, then its row."""
        if result == "done":
            await self.moved("open" if action == "open" else "closed")
        row = {"source": "PERANGKAT", "action": action, "which": "left", "result": result}
        await self.write("BARRIER", payload=row | more)

    # --- what was stored -----------------------------------------------------------------------

    async def rows(self, code: str | None = None) -> list[m.SiteEvent]:
        async with self.db() as s:
            q = select(m.SiteEvent).order_by(m.SiteEvent.created_at, m.SiteEvent.at)
            return [r for r in await s.scalars(q) if code in (None, r.code)]

    async def one(self, code: str) -> m.SiteEvent:
        rows = await self.rows(code)
        assert len(rows) == 1, [(r.source_id, r.data) for r in rows]
        return rows[0]

    async def verdicts(self) -> list[tuple[str, str, str | None]]:
        return [
            (r.data["process"], r.data["opened_by"], r.data["reason"])
            for r in await self.rows("PASSAGE")
        ]


@pytest.fixture
async def gate(db: Sessions) -> AsyncIterator[Gate]:
    g = Gate(db)
    await g.switch(True)
    await g.start()
    yield g
    await g.stop()


def wire(r: m.SiteEvent) -> dict[str, Any]:
    """The row as the contract's item, without its id."""
    at, until = (t.strftime("%Y-%m-%dT%H:%M:%SZ") if t else None for t in (r.at, r.until))
    visit = str(r.visit_id) if r.visit_id else None
    return {"revision": r.revision, "code": r.code, "at": at, "until": until, "lane": r.lane,
            "visit_id": visit, "data": r.data}  # fmt: skip


async def is_example(gate: Gate, code: str) -> None:
    example = {k: v for k, v in EXAMPLES[code].items() if k != "id"}
    assert wire(await gate.one(code)) == example


# --- each code is the contract's example -------------------------------------------------------


async def test_tag(gate: Gate) -> None:
    async with gate.db() as s, s.begin():
        truck = select(m.RfidTag.vehicle_id).where(m.RfidTag.epc == A_EPC).scalar_subquery()
        new = {"plate_display": "D 8129 ZV", "plate_key": "D8129ZV"}
        await s.execute(update(m.Vehicle).where(m.Vehicle.id == truck).values(**new))
        await s.execute(update(m.RfidTag).where(m.RfidTag.epc == A_EPC).values(epc=UNKNOWN_EPC))
    await gate.tag(UNKNOWN_EPC, 60)
    await gate.state("IDENTIFYING", attempt_id=uuid.uuid4(), rfid_epc=UNKNOWN_EPC)
    await gate.wait(20)
    await gate.tag(UNKNOWN_EPC, 78)
    await gate.wait(20)
    await gate.tag(UNKNOWN_EPC, 70)
    assert await gate.rows("TAG") == []
    await gate.wait(32)

    await is_example(gate, "TAG")


async def test_a_tag_never_leaves_more_than_4_characters(
    gate: Gate, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG, "spbe_edge")
    await gate.tag(UNKNOWN_EPC, 250)
    gate.database.down = True
    await gate.wait(32)
    gate.database.down = False
    await gate.wait(2)

    tag = await gate.one("TAG")
    assert (tag.data["tag"], tag.data["plate"], tag.data["strength"]) == ("9F3A", None, 100)
    assert UNKNOWN_EPC not in tag.source_id and UNKNOWN_EPC not in caplog.text


async def test_a_tag_read_on_two_lanes_is_one_and_again_later_another(gate: Gate) -> None:
    await gate.tag(A_EPC)
    await gate.tag(A_EPC, lane="OUT-1")
    await gate.wait(32)
    await gate.tag(A_EPC)
    await gate.wait(32)

    first, second = await gate.rows("TAG")
    assert (first.data["lanes"], second.data["lanes"]) == (["IN-1", "OUT-1"], ["IN-1"])


async def test_plate(gate: Gate) -> None:
    await gate.plate("d8129zv")
    await gate.wait(1)
    await is_example(gate, "PLATE")


async def test_claudes_plate_says_so(gate: Gate) -> None:
    await gate.plate("D 8129 ZV", raw="claude: D 8129 ZV")
    await gate.plate("nothing")
    await gate.wait(1)
    assert (await gate.one("PLATE")).data["by"] == "claude"


async def test_a_face_with_nobody_to_compare_comes_from_the_lanes_state(gate: Gate) -> None:
    face, attempt = LaneFace(reason="NO_CANDIDATES", score=0, live=0), uuid.uuid4()
    await gate.state("HOLD", attempt_id=attempt, face=face)
    await gate.state("HOLD", attempt_id=attempt, face=face, flags=["X"])
    await gate.wait(1)
    await is_example(gate, "FACE")


async def test_a_face_result_keeps_its_code_only(gate: Gate) -> None:
    more: dict[str, Any] = {"crew_id": uuid.uuid4(), "score": 0.9, "live_score": 0.9}
    result = FaceResult(ts=START, attempt_id=uuid.uuid4(), reason="NOT_LIVE", **more)
    await gate.say(FACE, result)
    await gate.wait(1)
    assert (await gate.one("FACE")).data == {"result": "NOT_LIVE"}


async def test_loop(gate: Gate) -> None:
    await gate.known()
    await gate.drive(12)
    await gate.wait(4)
    await is_example(gate, "LOOP")


async def test_barrier(gate: Gate) -> None:
    await gate.press()
    await gate.wait(1)
    await is_example(gate, "BARRIER")


async def test_hold(gate: Gate) -> None:
    visit = uuid.UUID(EXAMPLES["HOLD"]["visit_id"])
    async with gate.db() as s, s.begin():  # the visit is another table's row
        lane_id = await s.scalar(select(m.Lane.id).where(m.Lane.code == "IN-1"))
        attempt = m.Attempt(lane_id=lane_id, started_at=START)
        s.add(attempt)
        await s.flush()
        truck, site = await s.scalar(select(m.Vehicle.id)), await s.scalar(select(m.Site.id))
        more = {"gate_in_at": START, "state": "IN_SITE", "in_attempt_id": attempt.id}
        s.add(m.Visit(id=visit, site_id=site, flow="DISPATCH", vehicle_id=truck, **more))
    payload = {"from": "FACE_CHECK", "to": "HOLD", "reason": "FACE_MISMATCH", "flags": []}
    await gate.write("STATE_CHANGE", payload=payload, visit_id=visit)
    await gate.write("STATE_CHANGE", payload=payload | {"to": "IDLE", "reason": "LOOP_CLEAR"})
    await gate.wait(1)
    await is_example(gate, "HOLD")


async def test_tailgate(gate: Gate) -> None:
    await gate.write("ALERT", payload={"code": "TAILGATE", "plate": "D 8130 ZV"})
    await gate.wait(1)
    await is_example(gate, "TAILGATE")


async def heartbeat(gate: Gate, status: str, device: str = "anpr:IN-1") -> None:
    async with gate.db() as s, s.begin():
        s.add(m.DeviceHeartbeat(device_id=device, status=status, ts=gate.clock.now()))


async def test_device_and_its_return_is_a_new_revision(gate: Gate) -> None:
    await heartbeat(gate, "DOWN")
    await gate.wait(1)
    await is_example(gate, "DEVICE")
    async with gate.db() as s, s.begin():
        await s.execute(update(m.SiteEvent).values(sent_at=START, result="baru"))

    await gate.wait(100)
    await heartbeat(gate, "UP")
    await gate.wait(700)  # past the look back: nothing is read twice

    row = await gate.one("DEVICE")
    assert (row.revision, row.until) == (2, START + timedelta(seconds=101))
    assert (row.sent_at, row.result) == (None, None)


async def test_a_device_that_came_back_while_the_edge_was_away(gate: Gate) -> None:
    await heartbeat(gate, "DOWN")
    await gate.wait(1)
    await gate.stop()
    await gate.clock.advance(3000)
    await heartbeat(gate, "UP")
    await gate.start()
    await gate.wait(1)

    row = await gate.one("DEVICE")
    assert (row.revision, row.until) == (2, START + timedelta(seconds=3001))


async def test_a_device_down_since_before_the_switch_is_told(db: Sessions) -> None:
    g = Gate(db)
    await heartbeat(g, "DOWN")
    await g.clock.advance(86400)
    await g.switch(True)
    await g.start()
    await g.stop()
    assert (await g.one("DEVICE")).at == START


async def test_passage_has_the_contracts_keys_and_the_hook_gets_it(gate: Gate) -> None:
    await gate.known()
    await gate.plate("D 8129 ZV")
    await gate.drive(15)
    await gate.wait(11)

    row, example = await gate.one("PASSAGE"), EXAMPLES["PASSAGE"]
    # without a pass no direction; no photo yet
    want = example["data"] | {"direction": None, "photo_note": None}
    assert wire(row) == {k: v for k, v in example.items() if k != "id"} | {
        "revision": 1,
        "lane": None,
        "data": want,
    }
    assert [p.id for p in gate.passed] == [row.id]


# --- the recorder's own gaps -------------------------------------------------------------------


async def test_the_first_switch_on_ever_leaves_no_gap(gate: Gate) -> None:
    await gate.wait(2)
    assert await gate.rows() == []


async def test_a_quick_restart_is_a_gap_too(gate: Gate) -> None:
    await gate.known()
    await gate.stop()
    await gate.clock.advance(40)
    await gate.start("clear")
    await gate.wait(1)
    gap = await gate.one("SYSTEM")
    assert (gap.at, gap.until) == (START, START + timedelta(seconds=40))
    for _ in range(2):
        await gate.drive()
        await gate.wait(20)
    assert await gate.verdicts() == [
        ("UNKNOWN", "UNKNOWN", "EDGE_GAP"),
        ("NO", "NOT_APP", None),
    ]


async def test_a_restart_after_a_while_is_a_gap(gate: Gate) -> None:
    await gate.stop()
    async with gate.db() as s, s.begin():
        await s.execute(update(m.SyncState).values(value=START.isoformat()))
    await gate.clock.advance(300)
    await gate.start()

    example = {k: v for k, v in EXAMPLES["SYSTEM"].items() if k != "id"}
    assert wire(await gate.one("SYSTEM")) == example


@pytest.mark.parametrize("restarts", [False, True])
async def test_switched_off_and_on_is_a_gap_from_off_to_on(gate: Gate, restarts: bool) -> None:
    await gate.wait(1)
    await gate.switch(False)
    await gate.wait(12)
    off = gate.clock.now()
    if restarts:
        await gate.stop()
        await gate.start()
    await gate.press()  # while off: not recorded
    await gate.wait(30)
    await gate.switch(True)
    await gate.wait(12)
    await gate.press()
    await gate.wait(1)

    gap = await gate.one("SYSTEM")
    assert gap.data == {"what": "EDGE_GAP", "count": 1}
    assert abs(gap.at - off) <= timedelta(seconds=12)
    assert gap.until and gap.until - gap.at >= timedelta(seconds=30)
    assert (await gate.one("BARRIER")).at > gap.until


@pytest.mark.parametrize("restarts", [False, True])
async def test_a_pass_made_while_off_is_no_event_and_no_excuse(gate: Gate, restarts: bool) -> None:
    """Its truck may cross after the switch went on: no other gets its visit, none is accused."""
    await gate.known()
    await gate.switch(False)
    await gate.wait(12)
    await gate.pass_(A)
    await gate.wait(3)
    await gate.switch(True)
    await gate.wait(12)
    if restarts:
        await gate.stop()
        await gate.start("clear")
    await gate.drive()  # the first is unsure anyway
    await gate.wait(30)
    await gate.drive()
    await gate.wait(600)
    await gate.drive()
    await gate.wait(12)
    assert await gate.rows("BARRIER") == []
    first, second, late = await gate.verdicts()
    assert first == second == ("UNKNOWN", "UNKNOWN", "EDGE_GAP")
    assert late == ("NO", "NOT_APP", None)


async def test_the_pcs_clock_set_back(gate: Gate) -> None:
    await gate.known()
    await gate.drive()
    await gate.wait(15)
    await gate.pass_(A)
    await gate.wait(2)
    gate.set_clock(-3600)
    await gate.wait(2)
    for pause in (30, 600, 30):  # unsure as after a start; A's pass may be its; nothing any more
        await gate.drive()
        await gate.wait(pause)
    visit = await gate.pass_(B)
    await gate.drive()
    await gate.wait(12)

    assert await gate.verdicts() == [
        ("NO", "NOT_APP", None),
        ("UNKNOWN", "UNKNOWN", "EDGE_GAP"),
        ("UNKNOWN", "UNKNOWN", "EDGE_GAP"),
        ("NO", "NOT_APP", None),
        ("YES", "PASS", None),
    ]
    assert (await gate.rows("PASSAGE"))[-1].visit_id == visit
    assert (await gate.one("SYSTEM")).data["what"] == "EDGE_GAP"
    await gate.switch(False)
    await gate.wait(12)
    assert sum(map(len, gate.bus._subs.values())) == 0


@pytest.mark.parametrize("restarts", [False, True])
async def test_rows_of_the_wrong_time_mean_nothing_once_it_comes(
    gate: Gate, restarts: bool
) -> None:
    await gate.known()
    await gate.wait(50)
    await gate.pass_(A)
    await gate.drive()
    await gate.wait(15)
    if restarts:
        await gate.stop()
    gate.set_clock(-140)
    if restarts:
        await gate.start("clear")
    await gate.wait(2)
    await gate.drive()
    await gate.wait(110)
    visit = await gate.pass_(B)  # just before A's
    await gate.wait(20)
    await gate.drive()
    await gate.wait(12)
    row = (await gate.rows("PASSAGE"))[-1]
    assert (row.data["process"], row.visit_id) == ("YES", visit)


async def test_the_pcs_clock_set_forward_accuses_nobody(gate: Gate) -> None:
    await gate.known()
    await gate.pass_(A)
    await gate.tag(B_EPC)
    await gate.drive()  # not A: its pass waits for it
    await gate.wait(12)
    gate.set_clock(3600)
    await gate.wait(2)
    for pause in (30, 600, 12):
        await gate.drive()
        await gate.wait(pause)
    assert [(p, why) for p, _, why in await gate.verdicts()] == [
        ("UNKNOWN", "PLATE_DIFFERS"),
        ("UNKNOWN", "EDGE_GAP"),
        ("UNKNOWN", "EDGE_GAP"),
        ("NO", None),
    ]


async def test_a_truck_on_the_loop_when_the_clock_is_set_is_told(gate: Gate) -> None:
    await gate.known()
    await gate.loop("occupied")
    await gate.wait(3)
    gate.set_clock(-3600)
    await gate.wait(3)
    await gate.loop("clear")
    await gate.wait(12)
    assert (await gate.one("LOOP")).data["unsure"] is True
    assert await gate.verdicts() == [("UNKNOWN", "UNKNOWN", "EDGE_GAP")]


async def test_switch_off_no_rows_no_subscription(db: Sessions) -> None:
    g = Gate(db)
    await g.start()
    await g.press()
    await g.drive()
    await g.wait(30)
    assert sum(map(len, g.bus._subs.values())) == 0 and await g.rows() == []
    async with db() as s:
        assert (
            await s.scalar(select(m.SyncState.value).where(m.SyncState.key == "events_alive"))
            is None
        )
    await g.stop()


async def test_switched_off_the_bus_has_no_subscriber_left(gate: Gate) -> None:
    assert sum(map(len, gate.bus._subs.values())) == 2 * len(events.TOPICS)
    await gate.switch(False)
    await gate.wait(12)
    assert sum(map(len, gate.bus._subs.values())) == 0


async def test_cancelled_it_leaves_no_subscription(gate: Gate) -> None:
    await gate.stop()
    assert sum(map(len, gate.bus._subs.values())) == 0


# --- it may lose an event, never hold up the gate ----------------------------------------------


async def test_the_database_away_for_ten_minutes_of_a_rush(gate: Gate) -> None:
    await gate.known()
    gate.database.down = True
    for n in range(10):
        await gate.plate(f"D {n + 1} A")
        await gate.drive(20)
        await gate.wait(40)
        assert gate.bus.pending() == 0
    assert await gate.rows() == []
    gate.database.down = False
    await gate.wait(3)

    rows = await gate.rows()
    assert [r.data["plate"] for r in rows if r.code == "PLATE"] == [
        f"D {n + 1} A" for n in range(10)
    ]
    passages = await gate.rows("PASSAGE")
    assert len(passages) == len(await gate.rows("LOOP")) == 10
    assert [p.data["plate"] for p in passages] == [f"D {n + 1} A" for n in range(10)]
    assert [p.at for p in passages] == sorted(p.at for p in passages)
    assert await gate.rows("SYSTEM") == []


async def test_over_5000_events_the_oldest_go_and_are_counted(gate: Gate) -> None:
    gate.database.down = True
    for n in range(6000):
        await gate.plate(f"D {n + 1} A")
    await gate.wait(1)
    gate.database.down = False
    await gate.wait(12)

    plates = [r.data["plate"] for r in await gate.rows("PLATE")]
    assert len(plates) == 5000 and set(plates) == {f"D {n + 1} A" for n in range(1000, 6000)}
    assert (await gate.one("SYSTEM")).data == {"what": "EVENTS_DROPPED", "count": 1000}


async def test_a_hanging_database_never_fills_the_bus(
    gate: Gate, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(events, "DB_S", 0.05)
    gate.database.hangs = True
    await gate.clock.advance(1)  # a round now hangs
    for _ in range(50):
        await gate.tag(A_EPC)
        assert gate.bus.pending() == 0
    await gate.wait(1)
    gate.database.hangs = False
    await gate.press()
    await gate.wait(2)
    assert len(await gate.rows("BARRIER")) == 1


async def test_a_handler_that_fails_loses_one_event_only(
    gate: Gate, monkeypatch: pytest.MonkeyPatch
) -> None:
    with monkeypatch.context() as broken:
        broken.setattr(gate.recorder, "_plate", lambda *_: 1 / 0)
        await gate.plate("D 1 A")
    await gate.plate("D 2 A")
    await gate.wait(1)
    assert (await gate.one("PLATE")).data["plate"] == "D 2 A"


async def test_a_photo_that_fails_loses_no_passing(gate: Gate) -> None:
    def broken(_row: m.SiteEvent) -> None:
        raise RuntimeError

    gate.on_passed = broken
    await gate.known()
    for _ in range(2):
        await gate.drive()
        await gate.wait(12)
    assert len(await gate.rows("PASSAGE")) == 2


async def test_a_row_the_database_refuses_is_lost_alone(gate: Gate) -> None:
    await gate.plate("D 1 A")
    gate.recorder._keep(events._row("X", "bad", START, {"x": "\x00"}))
    await gate.plate("D 2 A")
    await gate.wait(2)
    assert [r.data["plate"] for r in await gate.rows("PLATE")] == ["D 1 A", "D 2 A"]
    assert (await gate.one("SYSTEM")).data == {"what": "EVENTS_DROPPED", "count": 1}


@pytest.mark.parametrize("why", ["evicted", "refused"])
async def test_a_truck_whose_pass_was_dropped_is_not_accused(
    gate: Gate, monkeypatch: pytest.MonkeyPatch, why: str
) -> None:
    await gate.known()
    data = {"action": "open", "which": "left", "why": "PASS", "result": "ok", "refusal": None}
    note = "\x00" if why == "refused" else ""
    gate.database.down = True
    gate.recorder._keep(events._row("BARRIER", "gate:1", START, data | {"note": note}, lane="IN-1"))
    if why == "evicted":
        monkeypatch.setattr(events, "MAX_KEPT", 3)
        for n in range(3):
            await gate.plate(f"D {n + 1} A")
    gate.database.down = False
    await gate.wait(30)
    await gate.drive()
    await gate.wait(12)
    assert await gate.rows("BARRIER") == []
    assert await gate.verdicts() == [("UNKNOWN", "UNKNOWN", "EDGE_GAP")]


async def test_a_refused_passage_does_not_stop_the_next_vehicle(
    gate: Gate, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = events._store

    async def refuses(s: AsyncSession, rows: list[m.SiteEvent]) -> None:
        for r in rows:
            if r.code == "PASSAGE" and r.at == START:
                r.data = r.data | {"plate": "\x00"}
        await store(s, rows)

    monkeypatch.setattr(events, "_store", refuses)
    await gate.known()
    for _ in range(2):
        await gate.drive()
        await gate.wait(8)
    await gate.plate("D 1 A")
    await gate.wait(12)
    assert (await gate.one("PASSAGE")).data["reason"] == "EDGE_GAP"
    assert len(await gate.rows("LOOP")) == 2 and len(await gate.rows("PLATE")) == 1
    dropped = await gate.one("SYSTEM")
    assert (dropped.at, dropped.until) == (START, START + timedelta(seconds=5))
    assert dropped.data["count"] == 1 and START not in [r.at for r in gate.passed]


async def test_a_move_that_found_no_room_counts_as_lost(gate: Gate) -> None:
    gate.database.down = True
    for _ in range(301):
        await gate.moved("open")
    gate.database.down = False
    await gate.wait(2)
    assert (await gate.one("SYSTEM")).data == {"what": "EVENTS_DROPPED", "count": 1}


async def test_a_row_that_got_its_visit_or_lane_is_sent_again(gate: Gate) -> None:
    for more in ({}, {"lane": "IN-1"}, {"lane": "IN-1", "visit_id": uuid.uuid4()}):
        async with gate.db() as s, s.begin():
            await events._store(s, [events._row("X", "one", START, {}, **cast(Any, more))])
    assert (await gate.one("X")).revision == 3


async def test_switched_off_with_much_in_memory_all_of_it_is_written(
    gate: Gate, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(events, "BATCH", 2)
    gate.database.down = True
    for n in range(5):
        await gate.plate(f"D {n + 1} A")
    await gate.switch(False)
    await gate.wait(12)
    gate.database.down = False
    await gate.wait(4)
    assert len(await gate.rows("PLATE")) == 5
    assert sum(map(len, gate.bus._subs.values())) == 0


async def test_vehicles_waiting_for_the_database_are_bounded_too(
    gate: Gate, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(events, "MAX_KEPT", 3)
    await gate.known()
    gate.database.down = True
    for _ in range(8):
        await gate.drive()
        await gate.wait(4)
    waiting = len(gate.recorder._gone)
    gate.database.down = False
    await gate.wait(12)
    assert waiting <= 3
    assert {v[0] for v in await gate.verdicts()} == {"UNKNOWN"}
    lost = (await gate.one("SYSTEM")).data["count"]
    assert lost + len(await gate.rows("PASSAGE")) + len(await gate.rows("LOOP")) == 16


async def test_no_vehicle_is_dropped_while_a_round_judges(
    gate: Gate, monkeypatch: pytest.MonkeyPatch
) -> None:
    passage = EventRecorder._passage

    async def crowded(rec: EventRecorder, *a: Any) -> m.SiteEvent:
        monkeypatch.setattr(events, "MAX_KEPT", 0)
        rec._make_room()
        monkeypatch.setattr(events, "MAX_KEPT", 5000)
        return await passage(rec, *a)

    monkeypatch.setattr(EventRecorder, "_passage", crowded)
    await gate.known()
    await gate.drive()
    await gate.wait(12)
    assert len(await gate.rows("PASSAGE")) == 1 and await gate.rows("SYSTEM") == []


async def test_a_round_judges_so_many_vehicles_and_no_more(
    gate: Gate, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(events, "JUDGED", 2, raising=False)
    await gate.known()
    gate.database.down = True
    for _ in range(5):
        await gate.drive()
        await gate.wait(12)
    gate.database.down = False
    seen = []
    for _ in range(3):
        await gate.wait(1)
        seen.append(len(await gate.rows("PASSAGE")))
    assert seen == [2, 4, 5]


async def test_switched_off_no_tag_stays_in_memory(gate: Gate) -> None:
    await gate.tag(UNKNOWN_EPC)
    await gate.switch(False)
    await gate.wait(12)
    assert UNKNOWN_EPC not in repr(vars(gate.recorder))


async def test_a_judgement_reads_so_many_rows_and_doubts_what_it_did_not_read(
    gate: Gate, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(events, "JUDGE_ROWS", 5, raising=False)
    await gate.known()
    await gate.pass_(A)
    for _ in range(6):
        await gate.wait(1)
        await gate.press()
    await gate.drive()
    await gate.wait(700)
    await gate.press()
    await gate.drive()
    await gate.wait(12)
    assert [v[0] for v in await gate.verdicts()] == ["UNKNOWN", "NO"]  # 10 minutes were read


async def test_a_stalled_round_judges_the_last_to_leave_by_its_own_raise(
    db: Sessions, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Two loops: both leave in one round, in the loops' order, not in the order they left."""
    monkeypatch.setitem(globals(), "CFG", BASE)
    g = Gate(db)
    await g.switch(True)
    await g.start("clear")

    async def at(second: int) -> None:  # no round runs meanwhile
        g.clock._now = START + timedelta(seconds=second)

    await at(1)
    await g.loop("occupied", "OUT-1")
    await at(6)
    await g.loop("clear", "OUT-1")
    await at(12)
    visit = await g.pass_(A)
    await at(14)
    await g.loop("occupied", "IN-1")
    await at(19)
    await g.loop("clear", "IN-1")
    await at(32)
    await g.wait(3)
    await g.stop()
    got = {r.at: (r.data["process"], r.visit_id) for r in await g.rows("PASSAGE")}
    assert got == {
        START + timedelta(seconds=1): ("NO", None),
        START + timedelta(seconds=14): ("YES", visit),
    }


async def test_two_starts_over_the_same_rows_double_nothing(gate: Gate) -> None:
    await heartbeat(gate, "DOWN")
    await gate.pass_(A)
    await gate.press()
    await gate.wait(2)
    before = [(r.id, r.revision, r.data) for r in await gate.rows()]
    await gate.stop()
    await gate.start()
    await gate.wait(20)
    after = [(r.id, r.revision, r.data) for r in await gate.rows() if r.code != "SYSTEM"]
    assert len(before) == 3 and after == before


async def test_rows_older_than_90_days_go(gate: Gate, monkeypatch: pytest.MonkeyPatch) -> None:
    old = uuid.UUID(int=events._id_at(timedelta(days=91)).int + 1)
    async with gate.db() as s, s.begin():
        s.add(m.SiteEvent(id=old, code="LOOP", at=START, source_id="old", data={}))
    await gate.press()
    await gate.wait(62)
    assert [r.code for r in await gate.rows()] == ["BARRIER"]


async def test_switched_off_they_still_go_once_a_day(db: Sessions) -> None:
    async def old(source: str) -> None:
        row = uuid.UUID(int=events._id_at(timedelta(days=91)).int + 1)
        async with db() as s, s.begin():
            s.add(m.SiteEvent(id=row, code="LOOP", at=START, source_id=source, data={}))

    g = Gate(db)
    await old("one")
    await g.start()
    await g.wait(21)
    assert await g.rows() == []
    await old("two")
    await g.wait(21)
    assert len(await g.rows()) == 1
    g.set_clock(86400)
    await g.wait(11)
    await g.stop()
    assert await g.rows() == []


# --- what the barrier did ----------------------------------------------------------------------


async def barrier(gate: Gate) -> tuple[str, str | None, str | None]:
    d = (await gate.one("BARRIER")).data
    return d["result"], d["refusal"], d["which"]


async def test_a_raise_its_relay_answered(gate: Gate) -> None:
    await gate.pass_(A)
    await gate.wait(1)
    row = await gate.one("BARRIER")
    assert (row.data["why"], *await barrier(gate)) == ("PASS", "ok", None, "left")
    assert row.visit_id and row.attempt_id


async def test_a_retried_raise_that_succeeds_is_confirmed(gate: Gate) -> None:
    await gate.cmd()
    for _ in range(3):
        await gate.wait(3)
        await gate.moved("fault")
    await gate.moved("open")
    await gate.wait(6)
    assert await barrier(gate) == ("ok", None, "left")


async def test_a_raise_nobody_answered_or_that_failed_is_unconfirmed(gate: Gate) -> None:
    await gate.cmd(basis="OVERRIDE")
    await gate.moved("fault")
    await gate.wait(19)
    assert await barrier(gate) == ("unconfirmed", None, "left")
    assert (await gate.one("BARRIER")).data["why"] == "OVERRIDE"


async def test_a_hand_press_does_not_confirm_a_failed_pass(gate: Gate) -> None:
    await gate.cmd()
    await gate.moved("fault")
    await gate.wait(2)
    await gate.moved("open")
    await gate.wait(1)
    row = {"source": "PERANGKAT", "action": "open", "which": "both", "result": "done"}
    await gate.write("BARRIER", payload=row)
    await gate.wait(18)
    got = {r.data["why"]: r.data["result"] for r in await gate.rows("BARRIER")}
    assert got == {"PASS": "unconfirmed", "HAND": "ok"}


@pytest.mark.parametrize(
    ("said", "want"),
    [
        ("closed", ("ok", None)),
        ("fault", ("unconfirmed", None)),
        (None, ("unconfirmed", None)),  # Palang Darurat skipped it
        ("the loop is not clear", ("refused", "LOOP_OCCUPIED")),
        ("lane OUT-1's loop cannot be read", ("refused", "LOOP_UNREADABLE")),
        ("lane OUT-1 still uses it", ("refused", "PORTAL_BUSY")),
    ],
)
async def test_a_lowering(gate: Gate, said: str | None, want: tuple[str, str | None]) -> None:
    await gate.moved("closed")  # the loop cleared: no relay moved
    await gate.cmd("close")
    if said in ("closed", "fault"):
        await gate.moved(said)
    elif said:
        await gate.alert("BARRIER_CLOSE_BLOCKED", f"barrier close refused: {said}")
    await gate.wait(6)
    assert (await barrier(gate))[:2] == want


async def test_presses_carry_their_own_result(gate: Gate) -> None:
    await gate.press("close", "LOOP_OCCUPIED")
    await gate.press("open", "FAULT")
    await gate.press("open", source="EMERGENCY")
    await gate.press("end_hold", source="EMERGENCY")
    reverse = {"action": "open", "basis": "REVERSE", "which": "both", "result": "done"}
    await gate.moved("open")
    await gate.write("BARRIER", payload=reverse)
    await gate.wait(12)
    got = [
        (r.data["why"], r.data["action"], r.data["result"], r.data["refusal"])
        for r in sorted(await gate.rows("BARRIER"), key=lambda r: r.id)
    ]
    assert sorted(got) == sorted(
        [
            ("HAND", "close", "refused", "LOOP_OCCUPIED"),
            ("HAND", "open", "unconfirmed", None),
            ("EMERGENCY", "open", "ok", None),
            ("REVERSE", "open", "ok", None),
        ]
    )


async def test_a_raise_whose_press_was_not_saved_still_counts(gate: Gate) -> None:
    await gate.known()
    await gate.moved("open")
    await gate.drive()
    await gate.wait(12)
    row = await gate.one("BARRIER")
    assert (row.data["why"], row.data["result"], row.data["which"]) == ("HAND", "ok", None)
    assert await gate.verdicts() == [("NO", "HAND", None)]


# --- the loop ----------------------------------------------------------------------------------


async def test_one_loop_input_shared_by_two_lanes_is_one_vehicle(gate: Gate) -> None:
    await gate.known()
    await gate.loop("occupied", "IN-1")
    await gate.wait(1)
    await gate.loop("occupied", "OUT-1")
    await gate.wait(5)
    await gate.loop("clear", "OUT-1")
    await gate.wait(1)
    await gate.loop("clear", "IN-1")
    await gate.wait(12)
    loop = await gate.one("LOOP")
    assert loop.until == START + timedelta(seconds=7)
    assert len(await gate.rows("PASSAGE")) == 1


async def test_a_loop_that_flaps_ten_times_is_one_vehicle(gate: Gate) -> None:
    await gate.known()
    for _ in range(10):
        await gate.drive(4)
        await gate.wait(2)
    await gate.wait(12)
    assert (await gate.one("LOOP")).at == START
    assert (await gate.one("PASSAGE")).until == START + timedelta(seconds=58)


async def test_clear_for_3_seconds_is_the_next_vehicle(gate: Gate) -> None:
    await gate.known()
    await gate.drive()
    await gate.wait(3)
    await gate.drive()
    await gate.wait(12)
    assert await gate.verdicts() == [
        ("NO", "NOT_APP", None),
        ("UNKNOWN", "NOT_APP", "CLOSE_BEHIND"),
    ]


async def test_an_edge_restarted_under_a_truck_accuses_nobody(gate: Gate) -> None:
    await gate.known()
    await gate.loop("occupied")
    await gate.wait(3)
    await gate.stop()
    await gate.clock.advance(20)
    await gate.start()
    await gate.loop("occupied")
    await gate.wait(3)
    await gate.loop("clear")
    await gate.wait(12)
    assert (await gate.one("LOOP")).data["unsure"] is True
    assert await gate.verdicts() == [("UNKNOWN", "UNKNOWN", "EDGE_GAP")]


async def test_a_truck_on_the_loop_at_the_start_is_told(db: Sessions) -> None:
    g = Gate(db)
    await g.switch(True)
    await g.start("occupied")
    await g.wait(3)
    await g.loop("clear")
    await g.wait(12)
    await g.stop()
    assert (await g.one("LOOP")).data["unsure"] is True
    assert await g.verdicts() == [("UNKNOWN", "UNKNOWN", "EDGE_GAP")]


async def test_an_empty_gate_at_the_start_is_no_vehicle_and_the_next_is_sure(db: Sessions) -> None:
    g = Gate(db)
    await g.switch(True)
    await g.start("clear")
    await g.wait(20)
    assert await g.rows() == []
    await g.drive()
    await g.wait(12)
    await g.stop()
    assert await g.verdicts() == [("NO", "NOT_APP", None)]


async def test_switched_on_under_a_truck_the_next_one_is_unsure(db: Sessions) -> None:
    """Its "clear" may be a board's first reading: it tells no vehicle and ends no doubt."""
    g = Gate(db)
    await g.start("occupied")
    await g.switch(True)
    await g.wait(25)
    await g.loop("clear")
    await g.wait(5)
    await g.drive()
    await g.wait(12)
    await g.stop()
    assert await g.verdicts() == [("UNKNOWN", "UNKNOWN", "EDGE_GAP")]


async def test_an_unreachable_board_makes_the_next_change_unsure_only(gate: Gate) -> None:
    await gate.known()
    await gate.alert("IO_UNREACHABLE")
    for _ in range(2):
        await gate.drive()
        await gate.wait(12)
    assert [r.data["unsure"] for r in await gate.rows("LOOP")] == [True, False]


async def test_a_board_lost_under_a_truck_makes_its_end_unsure(gate: Gate) -> None:
    await gate.known()
    await gate.loop("occupied")
    await gate.alert("IO_UNREACHABLE")
    await gate.wait(5)
    await gate.loop("clear")
    await gate.wait(4)
    assert (await gate.one("LOOP")).data["unsure"] is True


# --- a vehicle comes: the photo hook -----------------------------------------------------------


async def test_a_new_vehicle_at_an_idle_gate_is_told_once(gate: Gate) -> None:
    await gate.known()
    for lane in ("IN-1", "OUT-1"):
        await gate.state("IDLE", lane)
    for _ in range(3):  # flaps
        await gate.drive(3)
        await gate.wait(1)
    [(grab, idle)] = gate.came
    assert idle() is True
    await gate.state("IDENTIFYING", "OUT-1", attempt_id=uuid.uuid4())
    assert idle() is False
    await gate.wait(12)
    assert gate.grabs == [grab]


@pytest.mark.parametrize("case", ["not known yet", "unknown lane", "busy lane", "switched off"])
async def test_no_photo_is_asked(gate: Gate, case: str) -> None:
    if case != "not known yet":
        await gate.known()
    await gate.state("IDLE", "IN-1")
    if case != "unknown lane":
        await gate.state("HOLD" if case == "busy lane" else "IDLE", "OUT-1")
    if case == "switched off":
        gate.recorder._on = False
    await gate.loop("occupied")
    assert gate.came == []
    await gate.wait(3)
    await gate.loop("clear")
    await gate.wait(12)
    assert gate.grabs == [None]


async def test_a_photo_hook_that_fails_costs_no_event(
    gate: Gate, caplog: pytest.LogCaptureFixture
) -> None:
    def broken(_idle: Callable[[], bool]) -> None:
        raise RuntimeError("rtsp://admin:kode@camera")

    gate.on_came = broken
    await gate.known()
    for lane in ("IN-1", "OUT-1"):
        await gate.state("IDLE", lane)
    await gate.drive()
    await gate.wait(12)
    assert gate.grabs == [None] and len(await gate.rows("LOOP")) == 1
    assert "RuntimeError" in caplog.text and "admin" not in caplog.text


# --- the verdicts ------------------------------------------------------------------------------


async def test_a_truck_with_its_pass(gate: Gate) -> None:
    await gate.known()
    visit = await gate.pass_(A, basis="OVERRIDE")
    await gate.tag(A_EPC)
    await gate.drive()
    await gate.wait(12)
    row = await gate.one("PASSAGE")
    assert (row.visit_id, row.lane, row.data["direction"]) == (visit, "IN-1", "IN")
    assert (row.data["process"], row.data["allowed"], row.data["tag_plate"]) == ("YES", True, A)
    assert row.data["seen_by"] == ["loop", "tag"]


async def test_buka_pressed_twice_then_the_truck(gate: Gate) -> None:
    await gate.known()
    await gate.press()
    await gate.wait(2)
    await gate.press()
    await gate.drive()
    await gate.wait(12)
    assert await gate.verdicts() == [("NO", "HAND", None)]


@pytest.mark.parametrize(("held", "by"), [("OUT-1", "EMERGENCY"), ("IN-9", "NOT_APP")])
async def test_palang_darurat_of_its_own_portal(gate: Gate, held: str, by: str) -> None:
    await gate.known()
    gate.held = {held}
    await gate.drive()
    gate.held = set()
    await gate.wait(12)
    assert await gate.verdicts() == [("NO", by, None)]


async def test_a_refused_lowering_leaves_the_arm_maybe_up(gate: Gate) -> None:
    await gate.known()
    await gate.press("close", "LOOP_OCCUPIED")
    await gate.drive()
    await gate.wait(12)
    await gate.press("close")
    await gate.drive()
    await gate.wait(12)
    assert await gate.verdicts() == [
        ("NO", "UNKNOWN", "ARM_MAY_BE_UP"),
        ("NO", "NOT_APP", None),
    ]


async def test_a_vehicle_that_backed_out_and_one_let_in_by_hand(gate: Gate) -> None:
    await gate.known()
    for press in (False, True):
        await gate.loop("occupied")
        await gate.state("HOLD", attempt_id=uuid.uuid4())
        if press:
            await gate.press()
        await gate.wait(3)
        await gate.loop("clear")
        await gate.state("IDLE")
        await gate.wait(12)
    assert await gate.verdicts() == [
        ("UNKNOWN", "NOT_APP", "TURNED_BACK"),
        ("NO", "HAND", None),
    ]


@pytest.mark.parametrize(
    ("case", "by"), [("old press", "HAND"), ("unconfirmed", "UNKNOWN"), ("flicker", "NOT_APP")]
)
async def test_a_vehicle_that_backed_out_is_never_accused(gate: Gate, case: str, by: str) -> None:
    await gate.known()
    if case == "old press":
        await gate.press()
        await gate.wait(60)
    await gate.loop("occupied")
    await gate.state("HOLD", attempt_id=uuid.uuid4())
    if case == "unconfirmed":
        await gate.press(result="FAULT")
    await gate.wait(3)
    await gate.loop("clear")
    await gate.state("IDLE")
    if case == "flicker":
        await gate.wait(1)
        await gate.drive(3)
    await gate.wait(12)
    assert await gate.verdicts() == [("UNKNOWN", by, "TURNED_BACK")]


@pytest.mark.parametrize("press", [False, True])
async def test_a_pass_reset_under_a_truck_that_then_backs_out(gate: Gate, press: bool) -> None:
    await gate.known()
    await gate.loop("occupied")
    await gate.state("HOLD", attempt_id=uuid.uuid4())
    await gate.wait(5)
    await gate.state("IDLE")
    if press:
        await gate.press()
    await gate.wait(5)
    await gate.loop("clear")
    await gate.wait(12)
    left = ("NO", "HAND", None) if press else ("UNKNOWN", "NOT_APP", "TURNED_BACK")
    assert await gate.verdicts() == [left]


@pytest.mark.parametrize("state", ["HOLD", "IDENTIFYING"])
async def test_a_truck_that_drives_off_under_palang_darurat(gate: Gate, state: str) -> None:
    """Under a held-up arm a lane never reaches its barrier step: leaving is no turning back."""
    await gate.known()
    gate.held = {"IN-1", "OUT-1"}
    await gate.loop("occupied")
    await gate.tag(A_EPC)
    await gate.state(state, attempt_id=uuid.uuid4(), rfid_epc=A_EPC)
    await gate.wait(3)
    await gate.loop("clear")
    await gate.state("IDLE")
    gate.held = set()
    await gate.wait(12)
    assert await gate.verdicts() == [("NO", "EMERGENCY", None)]


async def test_a_flicker_in_hold_and_then_its_pass(gate: Gate) -> None:
    await gate.known()
    await gate.loop("occupied")
    await gate.state("HOLD", attempt_id=uuid.uuid4())
    await gate.loop("clear")
    await gate.state("IDLE")
    await gate.wait(1)
    await gate.loop("occupied")
    await gate.pass_(A)
    await gate.state("PASSING", attempt_id=uuid.uuid4())
    await gate.wait(3)
    await gate.loop("clear")
    await gate.wait(12)
    assert await gate.verdicts() == [("YES", "PASS", None)]


async def test_an_intruder_ahead_of_a_passed_truck_does_not_take_its_pass(gate: Gate) -> None:
    await gate.known()
    visit = await gate.pass_(A)
    await gate.tag(A_EPC, 60)  # waits behind
    await gate.tag(B_EPC, 90)
    await gate.drive()
    await gate.wait(4)
    await gate.tag(A_EPC, 90)
    await gate.drive()
    await gate.wait(12)
    b, a = await gate.rows("PASSAGE")
    assert (b.data["process"], b.data["reason"], b.data["tag_plate"], b.visit_id) == (
        "UNKNOWN",
        "PLATE_DIFFERS",
        B,
        None,
    )
    assert (a.data["process"], a.data["tag_plate"], a.visit_id) == ("YES", A, visit)


async def test_a_pass_is_carried_once_used_and_not_after_ten_minutes(gate: Gate) -> None:
    await gate.known()
    await gate.pass_(A)
    await gate.tag(B_EPC)
    await gate.drive()
    await gate.wait(620)
    await gate.drive()  # too late for A's pass
    await gate.wait(12)
    await gate.pass_(A)
    for _ in range(2):  # the second finds it used
        await gate.drive()
        await gate.wait(12)
    assert [v[0] for v in await gate.verdicts()] == ["UNKNOWN", "NO", "YES", "NO"]


async def test_two_passes_and_no_plate_the_other_truck_keeps_its_own(gate: Gate) -> None:
    await gate.known()
    await gate.pass_(A)
    await gate.wait(1)
    second = await gate.pass_(B)
    await gate.drive()
    await gate.wait(4)
    await gate.tag(B_EPC)
    await gate.drive()
    await gate.wait(12)
    one, two = await gate.rows("PASSAGE")
    assert (one.data["process"], one.visit_id, one.data["direction"]) == ("YES", None, "IN")
    assert (two.data["process"], two.visit_id) == ("YES", second)


async def test_a_raise_after_the_vehicle_left_is_the_next_ones(gate: Gate) -> None:
    await gate.known()
    await gate.drive()
    await gate.wait(1)
    visit = await gate.pass_(A)
    await gate.wait(5)
    await gate.drive()
    await gate.wait(12)
    first, second = await gate.rows("PASSAGE")
    assert (first.data["process"], first.data["opened_by"]) == ("NO", "NOT_APP")
    assert (second.data["process"], second.visit_id) == ("YES", visit)


@pytest.mark.parametrize("epc", [A_EPC, UNKNOWN_EPC])
async def test_the_tag_of_the_truck_before_is_not_the_followers(gate: Gate, epc: str) -> None:
    await gate.known()
    await gate.pass_(A)
    await gate.tag(epc)
    await gate.drive()
    await gate.wait(4)
    await gate.tag(epc)  # still in view, or the same truck's rear axles
    await gate.drive()
    await gate.wait(12)
    _, second = await gate.rows("PASSAGE")
    assert (second.data["process"], second.data["reason"]) == ("UNKNOWN", "CLOSE_BEHIND")
    assert second.data["tag_plate"] is None


async def test_the_rear_axles_that_turned_the_barrier_around(gate: Gate) -> None:
    await gate.known()
    await gate.pass_(A)
    await gate.tag(A_EPC)
    await gate.drive()
    await gate.cmd("close")
    await gate.moved("closed")
    await gate.wait(6)
    await gate.loop("occupied")
    await gate.wait(1)
    again = {"action": "open", "basis": "REVERSE", "which": "both", "result": "done"}
    await gate.write("BARRIER", payload=again)
    await gate.wait(4)
    await gate.loop("clear")
    await gate.wait(12)
    assert await gate.verdicts() == [
        ("YES", "PASS", None),
        ("UNKNOWN", "UNKNOWN", "CLOSE_BEHIND"),
    ]


def stored(code: str, at: int, until: int | None = None, **row: Any) -> m.SiteEvent:
    end = START + timedelta(seconds=until) if until is not None else None
    data = row.pop("data")
    return m.SiteEvent(code=code, at=START + timedelta(seconds=at), until=end, data=data, **row)


def test_a_sighting_by_the_camera_alone_uses_up_no_pass() -> None:
    visit = uuid.uuid4()
    raised = {"action": "open", "why": "PASS", "result": "ok"}
    rows = [
        stored("BARRIER", 0, data=raised, visit_id=visit, lane="IN-1"),
        stored("PASSAGE", 5, 8, data={"seen_by": ["camera"], "process": "YES", "plate": None}),
    ]
    v = Vehicle(START + timedelta(seconds=20), START + timedelta(seconds=30), frozenset({"loop"}))
    verdict = judge(v, around(rows, v))
    assert (verdict.process, verdict.visit_id) == ("YES", visit)


# --- beside the real lanes ---------------------------------------------------------------------


async def test_a_whole_pass_of_the_real_lane(db: Sessions, monkeypatch: pytest.MonkeyPatch) -> None:
    """The scenario's controllers and LaneIo, with the recorder beside them."""
    sc = scenario.load_scenario(HERE / "scenarios" / "receiving_happy.yaml")
    late = scenario.Step(at=sc.steps[-1].at + 25, loop="clear")
    sc = sc.model_copy(update={"steps": [*sc.steps, late], "switches": {"event_log": True}})
    jobs = scenario._Run.jobs

    def with_recorder(run: scenario._Run) -> list[Any]:
        rec = EventRecorder(
            run.cfg,
            db,
            run.bus,
            run.clock,
            lambda _lane: False,
            lambda _idle: None,
            lambda *_: None,
        )
        return [rec.run(), *jobs(run)]  # first, as in api/lanes.py

    monkeypatch.setattr(scenario._Run, "jobs", with_recorder)
    got = await scenario.play(sc, db, BASE)
    assert scenario.differences(sc.expect, got) == {}

    async with db() as s:
        rows = list(await s.scalars(select(m.SiteEvent)))
        visit = await s.scalar(select(m.Visit.id))
    moves = {r.data["action"]: r.data["result"] for r in rows if r.code == "BARRIER"}
    assert moves == {"open": "ok", "close": "ok"}
    [passage] = [r for r in rows if r.code == "PASSAGE"]
    assert (passage.data["process"], passage.data["opened_by"]) == ("YES", "PASS")
    assert (passage.visit_id, passage.lane) == (visit, "IN-1")


@pytest.mark.parametrize("name", ["events", "passages", "event_photos", "event_evidence"])
def test_it_only_listens(name: str) -> None:
    """No way to move a barrier or to speak on the bus from these modules."""
    path = Path(events.__file__).with_name(f"{name}.py")
    if not path.exists():
        pytest.skip("not built yet")
    for node in ast.walk(ast.parse(path.read_text())):
        if isinstance(node, ast.ImportFrom | ast.Import):
            assert "LaneIo" not in {a.name for a in node.names}
            assert "spbe_edge.devices.io" not in {a.name for a in node.names}
        if isinstance(node, ast.Attribute):
            assert node.attr != "publish"

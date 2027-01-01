"""The gate does the same with the event recorder as without it (design 2026-12-29-gate-events).

Every lane scenario is played on what `start_lanes` wires, on a fake clock: with no recorder, and
once for each way the recorder can be. All the gate said (every bus message, in order), did (every
relay) and wrote (every row but the recorder's own, once its late judgements are in) must be
equal, times on the fake clock included. Never loosen this: a difference is a gate that behaves
differently."""

import asyncio
import heapq
import json
import logging
import re
import threading
import time
from collections import Counter
from collections.abc import AsyncIterator, Callable, Coroutine
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from difflib import unified_diff
from pathlib import Path
from typing import Any, Literal

import pytest
import yaml
from conftest import EDGE, FACE_KEY, SEED
from fastapi import HTTPException
from helpers import ListSource, Scripted
from pydantic import BaseModel
from sqlalchemy import select, text, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from test_api_lanes import SCRIPT, STAFF
from test_foto_gate import URL, WEBP

from spbe_edge import event_evidence, event_photos, events, foto_gate
from spbe_edge.api import barrier
from spbe_edge.api import lanes as lanes_api
from spbe_edge.api.deps import Services
from spbe_edge.bus import Bus, Topic
from spbe_edge.clock import SETTLE_TURNS, Clock, FakeClock, _settle
from spbe_edge.config import CctvConfig, Settings, SpeakerConfig, load_config
from spbe_edge.db import models as m
from spbe_edge.db.models import Base
from spbe_edge.db.seed import load_seed_file
from spbe_edge.device_history import DeviceHistory
from spbe_edge.devices.camera import CameraRegistry
from spbe_edge.devices.io_sim import SimIoModule
from spbe_edge.devices.rfid import TagRules, route
from spbe_edge.devices.rfid_sim import SimRfidReader
from spbe_edge.sim import scenario as sim
from spbe_edge.topics import (
    ALERT,
    ANPR,
    ANPR_PENDING,
    BARRIER_CMD,
    BARRIER_STATE,
    FACE,
    LOOP,
    RFID,
    Alert,
    AnprPending,
    AnprRead,
    BarrierCmd,
    Barriers,
)

Sessions = async_sessionmaker[AsyncSession]
HERE = Path(__file__).parent
FILES = sorted((HERE / "scenarios").rglob("*.yaml"))
CFG = load_config(EDGE / "config.example.yaml")
PORTAL = {"barrier_coils": [1, 3], "close_coils": [2, 4], "loop_input": 0}  # the UJB gate
DEVICES = {t.name for t in (RFID, LOOP, ANPR, ANPR_PENDING, FACE, BARRIER_STATE)}
TAIL_S = 6  # after the last step: the recorder judges a vehicle that long after it left
JUDGE_AFTER = timedelta(seconds=1)  # not 10: every scenario is played six times
OURS = {"site_events", "event_photos"}  # the recorder's tables, and below its rows in others'
OURS_IN = {
    "sync_state": {events.ALIVE, events.STILL, event_evidence.UNTIL, event_evidence.ASKED},
    "gate_settings": {m.EVENT_LOG},
}
Mode = Literal["none", "off", "on", "raises", "refused", "hangs"]
MODES: tuple[Mode, ...] = ("off", "on", "raises", "refused", "hangs")


# --- scenarios with what only the whole gate has -------------------------------------------------


class Press(sim._Strict):
    """A button of the tablet: Perangkat's, or Palang Darurat."""

    action: Literal["open", "close"]
    which: Barriers = "both"
    emergency: bool = False


class GateStep(sim.Step):
    claude: str | None = None  # the plate Claude read, the camera having read none
    press: Press | None = None
    relay_fails: int | None = None  # the board's next pulses that fail


class GateScenario(sim.Scenario):
    portal: bool = False  # IN and OUT through one gate, over one loop, with lowering relays
    steps: list[GateStep]  # type: ignore[assignment]


def load(path: Path) -> GateScenario:
    return GateScenario.model_validate(yaml.safe_load(path.read_text()))


def config(sc: GateScenario, folder: Path) -> Settings:
    lanes = [
        ln.model_copy(update={"io": ln.io.model_copy(update=PORTAL if sc.portal else {})})
        for ln in CFG.lanes
    ]
    cctv = CctvConfig(url=URL, timeout_s=0.5, foto_dir=str(folder / "foto"))
    site = CFG.site.model_copy(update={"enforcement": sc.enforcement or CFG.site.enforcement})
    new = {"lanes": lanes, "cctv": cctv, "site": site, "speaker": SpeakerConfig()}
    return CFG.model_copy(update=new)


# --- the gate and what it did --------------------------------------------------------------------


class Steady(FakeClock):
    """What wakes at an instant is done, its database work too, before the next instant: the
    machine's speed never moves the gate's times. The recorder is not waited for."""

    def __init__(self, start: datetime) -> None:
        super().__init__(start)
        self.busy: Callable[[], bool] = lambda: False

    async def advance(self, seconds: float) -> None:
        end = self.now() + timedelta(seconds=seconds)
        await self.done()
        while self._sleepers and self._sleepers[0][0] <= end:
            self._now = self._sleepers[0][0]
            while self._sleepers and self._sleepers[0][0] <= self._now:
                wake = heapq.heappop(self._sleepers)[2]
                if not wake.done():
                    wake.set_result(None)
                await _settle()
            await self.done()
        self._now = end

    async def done(self) -> None:
        """Idle for that many turns in a row: what a lane told the relays last is done too."""
        limit, idle = time.monotonic() + sim.QUIET_LIMIT_S, 0
        while idle < SETTLE_TURNS:
            await asyncio.sleep(0)
            idle = 0 if self.busy() else idle + 1
            assert time.monotonic() < limit, "the gate's work did not end"


class Heard(Bus):
    """The bus, with all that was published, when and in its order."""

    def __init__(self, clock: Clock) -> None:
        super().__init__()
        self.clock = clock
        self.log: list[tuple[str, str, str, Any]] = []  # when, the lane, the topic, what
        self.drop: str | None = None  # a topic nobody hears, for the comparison's own test

    def publish(self, lane: str, topic: Topic[Any], payload: BaseModel) -> None:
        if topic.name == self.drop:
            return
        super().publish(lane, topic, payload)
        said = _plain(payload.model_dump(mode="json"))
        self.log.append((self.clock.now().isoformat(), lane, topic.name, said))


class Board(SimIoModule):
    """The relay board, with each pulse and when it came."""

    def __init__(self, clock: Clock) -> None:
        super().__init__(clock)
        self.clock, self.ok, self.fails = clock, True, 0
        self.pulses: list[tuple[str, int, int, bool]] = []

    async def pulse(self, coil: int, ms: int) -> None:
        bad, self.fails = self.fails > 0, max(0, self.fails - 1)
        self.pulses.append((self.clock.now().isoformat(), coil, ms, not bad))
        if bad:
            raise OSError("the relay board does not answer")
        await super().pulse(coil, ms)

    async def set_coil(self, coil: int, on: bool) -> None:
        self.pulses.append((self.clock.now().isoformat(), coil, int(on), True))
        await super().set_coil(coil, on)

    def close(self) -> None:
        pass


@dataclass
class Recorder:
    """How the recorder is in this run, and what became of it."""

    mode: Mode
    running: list[events.EventRecorder] = field(default_factory=list)
    history: DeviceHistory | None = None
    raised: int = 0
    busy: bool = False  # in a round: its database work is real time
    grabs: int = 0
    writing: int = 0  # presses and reversals on their way to the logbook
    warned: set[str] = field(default_factory=set)
    rows: Counter[str] = field(default_factory=Counter)  # what it stored, by code


@dataclass
class Gate(sim._Run):
    svc: Services = field(kw_only=True)
    steady: Steady = field(kw_only=True)
    board: Board = field(kw_only=True)
    recorder: Recorder = field(kw_only=True)
    seen: sim.Seen = field(kw_only=True)
    presses: list[tuple[str, asyncio.Task[None]]] = field(default_factory=list)

    def jobs(self) -> list[Coroutine[Any, Any, None]]:
        rules = TagRules(sim._bindings(self.cfg.lanes))
        return [route(self.readers, rules, self.bus, self.clock)]

    def working(self) -> bool:
        """The lanes', the gate photos' and the presses' work in hand; never the recorder's."""
        unheard = self.bus.pending() - sum(sub.qsize() for sub in self.seen)  # settle drains those
        lanes = any(c.busy for c in self.controllers.values())
        return lanes or unheard > 0 or bool(self.svc.foto.tasks) or self.recorder.writing > 0

    async def until(self, at: float, seen: sim.Seen) -> None:
        await self.clock.advance(at - self._elapsed())
        await self.settle(seen)

    async def settle(self, seen: sim.Seen) -> None:
        await self.steady.done()
        await super().settle(seen)

    async def step(self, step: sim.Step) -> None:
        assert isinstance(step, GateStep)
        lane, now = self.lane.id, self.clock.now()
        if step.claude is not None:
            attempt = self.controllers[lane].attempt_id
            assert attempt is not None
            self.bus.publish(lane, ANPR_PENDING, AnprPending(attempt_id=attempt, pending=True))
            read = AnprRead(
                ts=now,
                plate=step.claude,
                conf=0.0,
                raw_text=f"claude:{step.claude}",
                attempt_id=attempt,
            )
            self.bus.publish(lane, ANPR, read)
            self.bus.publish(lane, ANPR_PENDING, AnprPending(attempt_id=attempt, pending=False))
        elif step.press is not None:
            await self._press(step.press)
        elif step.relay_fails is not None:
            self.board.fails = step.relay_fails
        else:
            await super().step(step)

    async def _press(self, press: Press) -> None:
        """The API's own route; its pulse takes time, so the clock goes on meanwhile."""
        lane = self.lane.id
        if press.emergency:
            body = barrier.EmergencyIn(action=press.action, which=press.which)
            pressed = barrier.emergency(lane, body, self.svc, STAFF)
        elif press.action == "open":
            pressed = barrier.open_barrier(lane, self.svc, press.which, STAFF)
        else:
            pressed = barrier.close_barrier(lane, self.svc, press.which, x_staff_id=STAFF)
        self.presses.append((press.action, asyncio.create_task(pressed)))

    async def answers(self) -> list[tuple[str, Any]]:
        """What the tablet was told of each press."""
        out: list[tuple[str, Any]] = []
        for action, task in self.presses:
            try:
                await asyncio.wait_for(task, 5)
                out.append((action, None))
            except HTTPException as e:
                out.append((action, (e.status_code, e.detail)))
        return out


# --- the run -------------------------------------------------------------------------------------


UNIQUE = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[47][0-9a-f]{3}-[0-9a-f]{4}-[0-9a-f]{12}")
# the PC's own clock and the seed's fresh encryption: never the same twice, with or without us
REAL_TIME = {
    "event_id",
    "seq",
    "created_at",
    "updated_at",
    "face_at",
    "voice_epoch",
    "embedding_enc",
}


def _same_ids(value: object) -> list[str]:
    """The lines of `value`, each made-up id by the order it first shows in."""
    names: dict[str, str] = {}
    lines = json.dumps(value, indent=0, sort_keys=True, default=str)
    return UNIQUE.sub(lambda x: names.setdefault(x[0], f"id-{len(names)}"), lines).splitlines()


def _when(said: tuple[str, str, str, Any]) -> tuple[str, str, bool]:
    """Within one instant the database's speed decides which lane is first, and whether a lane is
    before a device: there only each lane's and each device's own order counts."""
    when, lane, topic, _ = said
    return when, lane, topic in DEVICES


def _plain(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: _plain(v) for k, v in value.items() if k not in REAL_TIME}
    return [_plain(v) for v in value] if isinstance(value, list) else value


async def _tables(db: Sessions) -> dict[str, list[Any]]:
    """Every row the gate wrote, table by table, in the order it wrote them."""
    out: dict[str, list[Any]] = {}
    async with db() as s:
        for table in sorted(set(Base.metadata.tables) - OURS):
            rows = [r for r in await s.scalars(text(f'SELECT to_jsonb(t) FROM "{table}" t'))]
            rows = [r for r in rows if table not in OURS_IN or r["key"] not in OURS_IN[table]]

            def order(row: dict[str, Any]) -> tuple[Any, ...]:
                content = UNIQUE.sub("", json.dumps(_plain(row), sort_keys=True))
                return str(row.get("lane_id")), row.get("seq", 0), row.get("created_at"), content

            out[table] = [_plain(r) for r in sorted(rows, key=order)]
    return out


async def _fresh(db: Sessions) -> None:
    """The seeded database again, as the `db` fixture leaves it."""
    keep = {"roles", "role_permissions", "role_actions"}
    tables = ", ".join(t.name for t in Base.metadata.sorted_tables if t.name not in keep)
    async with db() as s, s.begin():
        await s.execute(text(f"TRUNCATE {tables} CASCADE"))
        await load_seed_file(s, SEED, face_key=FACE_KEY)


REFUSES = (
    "CREATE FUNCTION no_events() RETURNS trigger LANGUAGE plpgsql AS "
    "$$ BEGIN RAISE EXCEPTION 'no'; END $$",
    "CREATE TRIGGER no_events BEFORE INSERT OR UPDATE OR DELETE ON site_events "
    "FOR EACH STATEMENT EXECUTE FUNCTION no_events()",
    "CREATE TRIGGER no_events BEFORE INSERT OR UPDATE ON sync_state "
    f"FOR EACH ROW WHEN (NEW.key = '{events.ALIVE}') EXECUTE FUNCTION no_events()",
)


async def _run_sql(db: Sessions, *lines: str) -> None:
    async with db() as s, s.begin():
        for sql in lines:
            await s.execute(text(sql))


class _NoFaces:
    """The face service: the scenario answers for it."""

    def __init__(self, *_: object) -> None:
        pass

    async def run(self) -> None:
        pass


@pytest.fixture
async def gate_db(pg_url: str) -> AsyncIterator[Sessions]:
    """The test database with its connections kept, as the edge has them: many runs in one test."""
    settings = {"synchronous_commit": "off"}  # nothing here has to outlive a power cut
    engine = create_async_engine(pg_url, connect_args={"server_settings": settings})
    yield async_sessionmaker(engine, expire_on_commit=False)
    await engine.dispose()


@asynccontextmanager
async def _recording(db: Sessions, mode: Mode, board: Board) -> AsyncIterator[Recorder]:
    """What start_lanes finds: the recorder as `mode` says, the relay board and the CCTV."""
    rec, go, _record = Recorder(mode), threading.Event(), barrier._record

    class History(DeviceHistory):
        def __init__(self, *args: Any) -> None:
            super().__init__(*args)
            rec.history = self

    class Watched(events.EventRecorder):
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            super().__init__(*args, **kwargs)
            rec.running.append(self)

        async def run(self) -> None:
            if mode != "none":
                await super().run()

        async def _safe_round(self) -> bool:
            rec.busy = True
            try:
                return await super()._safe_round()
            finally:
                rec.busy = False

        def _take(self, lane: str, event: BaseModel) -> None:
            if mode == "raises":
                rec.raised += 1
                raise RuntimeError("the recorder is broken")
            super()._take(lane, event)

    def grab(_url: str, _ms: int) -> bytes:
        rec.grabs += 1
        if mode == "hangs":
            go.wait(60)
        return WEBP

    async def record(*args: Any) -> None:
        rec.writing += 1
        try:
            await _record(*args)
        finally:
            rec.writing -= 1

    class Warned(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            rec.warned.add(record.getMessage())

    warned, logger = Warned(logging.WARNING), logging.getLogger("spbe_edge.events")
    logger.addHandler(warned)
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(lanes_api, "build", lambda _mod: board)
        patch.setattr(lanes_api, "has_loop", lambda _module, _input: True)
        patch.setattr(lanes_api, "EventRecorder", Watched)
        patch.setattr(lanes_api, "DeviceHistory", History)
        patch.setattr(lanes_api, "FaceService", _NoFaces)
        patch.setattr(events, "JUDGE_AFTER", JUDGE_AFTER)
        patch.setattr(barrier, "_record", record)
        patch.setattr(event_photos, "_grab", grab)
        patch.setattr(foto_gate, "_grab", lambda _url, _ms: WEBP)
        if mode == "refused":
            await _run_sql(db, *REFUSES)
        try:
            yield rec
        finally:
            go.set()
            logger.removeHandler(warned)
            if mode == "refused":
                await _run_sql(db, "DROP FUNCTION no_events() CASCADE")


async def play(
    sc: GateScenario,
    db: Sessions,
    mode: Mode,
    folder: Path,
    drop: str | None = None,
    expects: bool = True,
) -> tuple[list[str], Recorder]:
    """The scenario on the whole gate: all it said, did and wrote, and the recorder's own lot."""
    await _fresh(db)
    cfg, clock = config(sc, folder), Steady(sc.start)
    bus, board = Heard(clock), Board(clock)
    await sim._switches(sc, db)
    async with db() as s, s.begin():
        s.add(m.GateSetting(key=m.EVENT_LOG, enabled=mode not in ("none", "off")))
    given = await sim._given(sc, db, cfg)
    svc = Services(
        cfg=cfg,
        sessions=db,
        face=Scripted(SCRIPT).engine(),
        cameras=CameraRegistry(lambda _cfg: ListSource([])),
        face_key=FACE_KEY,
        bus=bus,
        clock=clock,
    )
    async with _recording(db, mode, board) as rec:
        lanes_api.start_lanes(svc)
        with bus.subscribe(sc.lane, ALERT) as told, bus.subscribe(sc.lane, BARRIER_STATE) as moved:
            seen = (told, moved)
            run = Gate(
                sc,
                cfg,
                db,
                clock,
                bus,
                dict(svc.lanes),
                {sim.SIM_READER: SimRfidReader(clock)},
                {mod.id: board for mod in cfg.devices.io_modules},
                svc=svc,
                steady=clock,
                board=board,
                recorder=rec,
                seen=seen,
            )
            clock.busy = run.working
            tags = [asyncio.create_task(job) for job in run.jobs()]
            try:
                await run.start(seen)
                await _listening(rec)
                bus.drop = drop
                for step in sc.steps:
                    await run.until(step.at, seen)
                    await run.step(step)
                    await run.settle(seen)
                for second in range(1, TAIL_S + 1):  # each round is waited for, in every mode alike
                    await run.until(sc.steps[-1].at + second, seen)
                    await _rested(rec)
                did = {
                    "bus": sorted(bus.log, key=_when),
                    "relays": list(board.pulses),
                    "tablet": await run.answers(),
                    "tables": await _tables(db),
                }
                outcome = await sim._outcome(run, given)
                if mode in ("on", "hangs"):
                    await _stored(db, _to_store(sc, did))
                async with db() as s:
                    rec.rows.update(await s.scalars(select(m.SiteEvent.code)))
            finally:
                await lanes_api.stop_lanes(svc)
                for tag in tags:
                    tag.cancel()
                await asyncio.gather(*tags, return_exceptions=True)
    if expects:
        assert sim.differences(sc.expect, outcome) == {}
    return _same_ids(did), rec


async def _listening(rec: Recorder) -> None:
    """The services have read what they begin with: their database is real time, the clock is not.
    The recorder has read its switch, so what comes next is its to record."""
    for _ in range(5000):
        listens = rec.mode in ("none", "off") or rec.running[0]._on
        if listens and rec.history is not None and rec.history.stored is not None:
            return
        await asyncio.sleep(0.001)
    raise TimeoutError("the services did not start")


def _to_store(sc: GateScenario, did: dict[str, Any]) -> Counter[str]:
    """What a recorder at work must have stored of this run."""
    said = Counter(topic for _, _, topic, _ in did["bus"])
    moves = [e for e in did["tables"]["gate_events"] if e["type"] == "BARRIER"]
    passed = sum(step.loop == "clear" for step in sc.steps)
    want = {"PLATE": said["anpr"], "FACE": said["face"], "BARRIER": len(moves), "PASSAGE": passed}
    return Counter(want)


async def _rested(rec: Recorder) -> None:
    for _ in range(30000):
        if not rec.busy:
            return
        await asyncio.sleep(0.001)
    raise TimeoutError("the recorder did not finish its round")


async def _stored(db: Sessions, want: Counter[str]) -> None:
    """All of it was in, the judgements too, when the tables were read."""
    async with db() as s:
        have = Counter(await s.scalars(select(m.SiteEvent.code)))
    assert want <= have, f"recorded {dict(have)}, not {dict(want)}: this run proves nothing"


# --- the tests -----------------------------------------------------------------------------------

COVERS = {  # what the design asks to be proven, and the scenario that plays it
    "the tag alone": "anpr_miss_warn",
    "the camera's plate": "receiving_happy",
    "the camera's plate, no tag": "camera_plate_only",
    "the tag's plate": "plate_from_rfid_warn",
    "Claude's answer": "claude_plate",
    "Face ID passed": "receiving_happy",
    "Face ID failed, then rescanned": "face_failed_then_rescanned",
    "a HOLD allowed": "plate_rfid_mismatch_override_allow",
    "a HOLD rejected": "vehicle_unknown_reject",
    "Palang Darurat": "palang_darurat",
    "a raise tried again": "raise_retried",
    "a barrier raised again onto a vehicle": "raised_again_while_lowering",
    "a vehicle no pass knows": "no_process_then_a_pass",
}
GRABS = {
    "no_process_then_a_pass": 2,
    "palang_darurat": 1,
    "raised_again_while_lowering": 1,
}  # the recorder's CCTV photos


def test_every_way_through_the_gate_is_played() -> None:
    assert set(COVERS.values()) <= {p.stem for p in FILES}


def changes(before: list[str], after: list[str]) -> str:
    return "\n".join([*unified_diff(before, after, "without", "with", lineterm="", n=4)][:80])


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.stem)
async def test_the_gate_is_unchanged(path: Path, gate_db: Sessions, tmp_path: Path) -> None:
    sc = load(path)
    before, _ = await play(sc, gate_db, "none", tmp_path)

    for mode in MODES:
        if mode == "hangs" and path.stem not in GRABS:
            continue  # "on" took no photo (asserted below): there is nothing to hang
        after, rec = await play(sc, gate_db, mode, tmp_path)

        if differs := changes(before, after):
            pytest.fail(f"the gate differs with the recorder: {mode}\n{differs}", pytrace=False)
        _was_so(rec, path.stem)


def _was_so(rec: Recorder, name: str) -> None:
    """The recorder was what the run says it was: else equal runs prove nothing."""
    grabs = GRABS.get(name, 0)
    match rec.mode:
        case "off":
            assert not rec.rows and not rec.grabs
        case "on":
            assert rec.grabs == grabs and not rec.warned
        case "hangs":
            assert rec.grabs == 1  # the first still hangs: no second one is started
        case "raises":
            assert rec.raised > 0 and any("not taken" in w for w in rec.warned)
        case "refused":
            assert not rec.rows and "gate events not written: DBAPIError" in rec.warned


async def _speaks(self: events.EventRecorder, lane: str) -> None:
    alert = Alert(ts=self.clock.now(), code="X", message="", severity="info")
    self.bus.publish(lane, ALERT, alert)


async def _writes(self: events.EventRecorder, _lane: str) -> None:
    async with self.sessions() as s, s.begin():
        await s.execute(update(m.Attempt).values(flags=["X"]))


async def _sets(self: events.EventRecorder, _lane: str) -> None:
    async with self.sessions() as s, s.begin():
        await s.merge(m.SyncState(key="docs_pulled_at", value="X"))


MEDDLES = {"a message more": _speaks, "a row changed": _writes, "a setting changed": _sets}


async def test_a_row_changed_by_the_late_judgement_is_seen(
    gate_db: Sessions, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    sc = load(HERE / "scenarios" / "receiving_happy.yaml")
    before, _ = await play(sc, gate_db, "none", tmp_path)
    passage = events.EventRecorder._passage

    async def meddling(self: events.EventRecorder, *args: Any) -> m.SiteEvent:
        await _writes(self, "")
        return await passage(self, *args)

    monkeypatch.setattr(events.EventRecorder, "_passage", meddling)
    after, _ = await play(sc, gate_db, "on", tmp_path, expects=False)
    assert changes(before, after)


@pytest.mark.parametrize("fault", ["a command lost", *MEDDLES])
async def test_a_gate_that_differs_is_seen(
    fault: str, gate_db: Sessions, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    sc = load(HERE / "scenarios" / "receiving_happy.yaml")
    before, _ = await play(sc, gate_db, "none", tmp_path)
    if fault == "a command lost":
        after, _ = await play(sc, gate_db, "none", tmp_path, BARRIER_CMD.name, False)
    else:
        meddles = MEDDLES[fault]
        take = events.EventRecorder._take
        begun: list[asyncio.Task[None]] = []

        def meddling(self: events.EventRecorder, lane: str, event: BaseModel) -> None:
            take(self, lane, event)
            if isinstance(event, BarrierCmd):
                begun.append(asyncio.create_task(meddles(self, lane)))

        monkeypatch.setattr(events.EventRecorder, "_take", meddling)
        after, _ = await play(sc, gate_db, "on", tmp_path, expects=False)
        assert begun

    assert changes(before, after)

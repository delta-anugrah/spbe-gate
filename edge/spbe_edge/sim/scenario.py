"""Gate scenarios (SPEC-EDGE §9): a YAML script of what the devices, the face service and the
tablet do at which second, played on the sim devices (rfid_sim, io_sim) and a fake clock against
a DB, with what should come of it (`expect`). Tests (run_scenario) and tools/sim.py play them."""

import asyncio
import uuid
from collections.abc import Awaitable, Callable, Coroutine, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal, Self

import yaml
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import delete, or_, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from spbe_edge.bus import Bus, Subscription
from spbe_edge.clock import FakeClock
from spbe_edge.config import LaneConfig, Settings
from spbe_edge.db import models as m
from spbe_edge.db import repo
from spbe_edge.devices.io import LaneIo
from spbe_edge.devices.io_sim import SimIoModule
from spbe_edge.devices.rfid import Binding, TagRules, route
from spbe_edge.devices.rfid_sim import SimRfidReader
from spbe_edge.orchestrator.controller import LaneController
from spbe_edge.orchestrator.gate import link, portal
from spbe_edge.topics import (
    ALERT,
    ANPR,
    BARRIER_CMD,
    BARRIER_STATE,
    FACE,
    Alert,
    AnprRead,
    BarrierCmd,
    BarrierState,
    FaceResult,
)

START = datetime(2026, 11, 4, 3, 0, tzinfo=UTC)  # 10:00 WIB, while the seed's documents are valid
STEP_S = 0.1  # the clock moves this far at a time: the devices' polls and the RFID decisions
SETTLE_S = 1.0  # after the last step: an RFID decision and a loop debounce still on their way
QUIET_LIMIT_S = 10.0  # real seconds the lanes get to handle what came at one instant
Sessions = async_sessionmaker[AsyncSession]
Seen = tuple[Subscription[Alert], Subscription[BarrierState]]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, populate_by_name=True)


class Rfid(_Strict):
    epc: str
    rssi: float = -50.0


class Anpr(_Strict):
    plate: str
    conf: float = 0.9


class Face(_Strict):
    crew_id: str | None  # a crew code such as AMT-001; null: the face matched nobody
    score: float
    live_score: float


class ChecklistStep(_Strict):
    apd_ok: bool
    seal_ok: bool | None = None
    qty_ok: bool | None = None
    notes: str | None = None  # required when the barrier opens despite failed checks
    photos: list[str] = []  # the seal photo: not taken by the lane yet (T-12)


class OverrideStep(_Strict):
    action: Literal["allow", "reject"]
    reason: str


class ExitQty(_Strict):
    qty: float | None = None


class DocumentStep(_Strict):
    type: Literal["SPA", "LO"]
    number: str  # as the gate keeper types it


class Step(_Strict):
    at: float = Field(ge=0)  # seconds from the start
    lane: str | None = None  # the lane it happens at; None: the scenario's
    loop: Literal["occupied", "clear"] | None = None
    rfid: Rfid | None = None
    anpr: Anpr | None = None
    face: Face | None = None
    document: DocumentStep | None = Field(None, alias="tablet.document")
    checklist: ChecklistStep | None = Field(None, alias="tablet.checklist")
    override: OverrideStep | None = Field(None, alias="tablet.override")
    exit_qty: ExitQty | None = Field(None, alias="tablet.exit_qty")
    recheck: dict[str, Any] | None = Field(None, alias="tablet.recheck")
    retry_face: dict[str, Any] | None = Field(None, alias="tablet.retry_face")
    barrier: Literal["open", "close"] | None = None  # a command straight to the IO driver

    @model_validator(mode="after")
    def _one_thing(self) -> Self:
        if len(self.model_fields_set - {"at", "lane"}) != 1:
            raise ValueError(f"a step at {self.at} s must do exactly one thing")
        return self


class Inside(_Strict):
    """A vehicle let in earlier: its visit is open (for the exit scenarios)."""

    plate: str
    unloading: bool = False  # the START and END readings recorded
    qc: bool = False  # the QC sampling recorded


class Given(_Strict):
    inside: Inside | None = None


class VisitSeen(_Strict):
    state: str
    flow: str


class TransactionSeen(_Strict):
    kind: str
    qty: float
    variance: float | None = None


class Expect(_Strict):
    """Only what is given is checked."""

    final_state: str | None = None
    barrier_opened: bool | None = None
    visit: VisitSeen | None = None
    flags: list[str] | None = None
    holds: list[str] | None = None  # the HOLD codes, in order
    outcome: str | None = None  # of the lane's last attempt
    transaction: TransactionSeen | None = None
    alerts: list[str] | None = None  # the alert codes on the lane, in order
    document_status: str | None = None  # of the visit's document (null: none)
    states: dict[str, str] | None = None  # every lane's final state, by lane id


class Scenario(_Strict):
    name: str
    site: str
    lane: str
    seed: str  # the seed the DB holds
    enforcement: Literal["warn", "block"] | None = None  # None: the config's
    full_flow: bool = True  # every optional check on (gate_settings); false: the gate alone
    # one lane used both ways: every lane on the first lane's barriers and loop (SPEC-EDGE §4.7)
    shared_gate: bool = False
    timeouts: dict[str, float] = {}  # over the config's, e.g. pass_wait_s
    start: AwareDatetime = START
    given: Given = Given()
    steps: list[Step]
    expect: Expect

    @model_validator(mode="after")
    def _in_order(self) -> Self:
        times = [s.at for s in self.steps]
        if times != sorted(times):
            raise ValueError("steps must come in time order")
        return self


@dataclass
class Outcome:
    final_state: str
    barrier_opened: bool
    visit: VisitSeen | None
    flags: list[str]
    holds: list[str]
    outcome: str | None
    transaction: TransactionSeen | None
    alerts: list[str]
    document_status: str | None
    states: dict[str, str]


Played = Callable[[Path], Awaitable[tuple[Scenario, Outcome]]]


def load_scenario(path: Path) -> Scenario:
    return Scenario.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))


def differences(expect: Expect, got: Outcome) -> dict[str, tuple[object, object]]:
    """What `got` gets wrong of what `expect` asks: name -> (expected, got)."""
    wrong: dict[str, tuple[object, object]] = {}
    for name in sorted(expect.model_fields_set):
        want, have = getattr(expect, name), getattr(got, name)
        if want != have:
            wrong[name] = (want, have)
    return wrong


SIM_READER = "rfid-sim"  # one sim reader, lane k on antenna k + 1 (the gate's are set on a page)


def _antenna(lanes: Sequence[LaneConfig], lane_id: str) -> int:
    return next(k for k, ln in enumerate(lanes) if ln.id == lane_id) + 1


def _bindings(lanes: Sequence[LaneConfig]) -> dict[tuple[str, int], Binding]:
    return {(SIM_READER, k + 1): Binding(ln.id, -65) for k, ln in enumerate(lanes)}


@dataclass
class _Run:
    """One scenario on its lanes: the controllers, the sim devices, what the lane published."""

    sc: Scenario
    cfg: Settings
    sessions: Sessions
    clock: FakeClock
    bus: Bus
    controllers: dict[str, LaneController]
    readers: dict[str, SimRfidReader]
    modules: dict[str, SimIoModule]
    alerts: list[Alert] = field(default_factory=list)
    barrier: list[BarrierState] = field(default_factory=list)

    def lane(self, lane_id: str | None = None) -> LaneConfig:
        return next(ln for ln in self.cfg.lanes if ln.id == (lane_id or self.sc.lane))

    def jobs(self) -> list[Coroutine[Any, Any, None]]:
        pulse = self.cfg.timeouts.barrier_pulse_ms
        ios = [
            LaneIo(ln, self.modules[ln.io.module], pulse, self.bus, self.clock)
            for ln in self.cfg.lanes
        ]
        on = list(zip(self.cfg.lanes, ios, strict=True))
        for ln, io in on:  # as start_lanes: lanes on one portal see each other's loop and hold
            io.sharing = [o for k, o in on if o is not io and portal(k) == portal(ln)]
        return [
            route(self.readers, TagRules(_bindings(self.cfg.lanes)), self.bus, self.clock),
            *(io.run() for io in ios),
            *(c.run() for c in self.controllers.values()),
        ]

    async def start(self, seen: Seen) -> None:
        """The lanes and devices running, on the bus, before the first step."""
        await self.clock.advance(0)
        await self.settle(seen)

    async def until(self, at: float, seen: Seen) -> None:
        """The clock moved to `at` seconds, everything that came of it handled."""
        while (left := at - self._elapsed()) > 1e-9:
            await self.clock.advance(min(STEP_S, left))
            await self.settle(seen)

    def _elapsed(self) -> float:
        return (self.clock.now() - self.sc.start).total_seconds()

    async def settle(self, seen: Seen) -> None:
        """Wait (real time) for the lanes to handle what was published: the clock is fake, the
        DB is not."""
        loop = asyncio.get_running_loop()
        deadline = loop.time() + QUIET_LIMIT_S
        while True:
            self.alerts += _drain(seen[0])
            self.barrier += _drain(seen[1])
            busy = any(c.busy for c in self.controllers.values())
            if not busy and self.bus.pending() == 0:
                return
            if loop.time() > deadline:
                raise TimeoutError(f"{self.sc.name}: the lanes did not settle")
            await asyncio.sleep(0.001)

    async def step(self, step: Step) -> None:
        lane, bus, now = self.lane(step.lane), self.bus, self.clock.now()
        controller = self.controllers[lane.id]
        if step.loop is not None:
            self.modules[lane.io.module].inputs[lane.io.loop_input] = step.loop == "occupied"
        elif step.rfid is not None:
            antenna = _antenna(self.cfg.lanes, lane.id)
            self.readers[SIM_READER].inject(step.rfid.epc, antenna, step.rfid.rssi)
        elif step.anpr is not None:
            plate = step.anpr.plate
            bus.publish(
                lane.id, ANPR, AnprRead(ts=now, plate=plate, conf=step.anpr.conf, raw_text=plate)
            )
        elif step.face is not None:
            bus.publish(lane.id, FACE, await self._face(step.face, controller))
        elif step.document is not None:
            await controller.document(step.document.type, step.document.number)
        elif step.checklist is not None:
            c = step.checklist
            await controller.checklist(
                apd_ok=c.apd_ok, seal_ok=c.seal_ok, qty_ok=c.qty_ok, notes=c.notes
            )
        elif step.override is not None:
            await controller.override(step.override.action, step.override.reason)
        elif step.exit_qty is not None:
            await controller.exit_qty(step.exit_qty.qty)
        elif step.recheck is not None:
            await controller.recheck()
        elif step.retry_face is not None:
            await controller.retry_face()
        elif step.barrier is not None:
            bus.publish(lane.id, BARRIER_CMD, BarrierCmd(action=step.barrier, reason="scenario"))

    async def _face(self, face: Face, controller: LaneController) -> FaceResult:
        """What the face service would answer for the lane's pass."""
        if controller.attempt_id is None:
            raise ValueError(f"{self.sc.name}: a face with no vehicle at the gate")
        crew_id = None
        if face.crew_id is not None:
            async with self.sessions() as s:
                crew_id = await s.scalar(select(m.Crew.id).where(m.Crew.code == face.crew_id))
        if crew_id is None:
            reason = "NO_MATCH"
        elif face.live_score < self.cfg.face.live_threshold:
            reason = "NOT_LIVE"
        else:
            reason = "MATCH"
        return FaceResult(
            ts=self.clock.now(),
            attempt_id=controller.attempt_id,
            reason=reason,
            crew_id=crew_id,
            score=face.score,
            live_score=face.live_score,
        )


async def play(sc: Scenario, sessions: Sessions, cfg: Settings) -> Outcome:
    """Play `sc` on every configured lane (they share the RFID reader), with the sim devices of
    the config's readers and IO modules, and tell what came of it on its lane."""
    if sc.enforcement is not None:
        site = cfg.site.model_copy(update={"enforcement": sc.enforcement})
        cfg = cfg.model_copy(update={"site": site})
    if sc.timeouts:
        cfg = cfg.model_copy(update={"timeouts": cfg.timeouts.model_copy(update=sc.timeouts)})
    if sc.shared_gate:
        io = cfg.lanes[0].io
        cfg = cfg.model_copy(
            update={"lanes": [ln.model_copy(update={"io": io}) for ln in cfg.lanes]}
        )
    clock, bus = FakeClock(sc.start), Bus()
    controllers = {ln.id: LaneController(ln, cfg, sessions, bus, clock) for ln in cfg.lanes}
    for c in controllers.values():
        c.loop_sensor = True  # the sim IO module's loop input
    link(controllers.values())
    run = _Run(
        sc,
        cfg,
        sessions,
        clock,
        bus,
        controllers,
        {SIM_READER: SimRfidReader(clock)},
        {mod.id: SimIoModule(clock) for mod in cfg.devices.io_modules},
    )
    await _switches(sc, sessions)
    given = await _given(sc, sessions, cfg)
    with bus.subscribe(sc.lane, ALERT) as alerts, bus.subscribe(sc.lane, BARRIER_STATE) as barrier:
        seen = (alerts, barrier)
        tasks = [asyncio.create_task(job) for job in run.jobs()]
        try:
            await run.start(seen)
            for step in sc.steps:
                await run.until(step.at, seen)
                await run.step(step)
                await run.settle(seen)  # its effects handled at its own instant
            last = sc.steps[-1].at if sc.steps else 0.0
            await run.until(last + SETTLE_S, seen)
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
    return await _outcome(run, given)


async def _switches(sc: Scenario, sessions: Sessions) -> None:
    async with sessions() as s, s.begin():
        await s.execute(delete(m.GateSetting))
        s.add_all(m.GateSetting(key=k, enabled=sc.full_flow) for k in m.GATE_SWITCHES)


async def _given(sc: Scenario, sessions: Sessions, cfg: Settings) -> uuid.UUID | None:
    """The open visit of a vehicle let in earlier, with what was recorded inside."""
    inside = sc.given.inside
    if inside is None:
        return None
    lane_in = next(ln for ln in cfg.lanes if ln.direction == "IN")
    async with sessions() as s, s.begin():
        site = await repo.site_by_code(s, cfg.site.code)
        lane = await repo.lane_by_code(s, cfg.site.code, lane_in.id)
        vehicle = await s.scalar(select(m.Vehicle).where(m.Vehicle.plate_display == inside.plate))
        if site is None or lane is None or vehicle is None:
            raise ValueError(f"{sc.name}: {inside.plate} or the site is not in the seed")
        doc = await s.scalar(  # the seed's open SPA (skid tank) or its agent's LO
            select(m.Document).where(
                m.Document.status == "OPEN",
                m.Document.valid_from <= sc.start,
                m.Document.valid_to >= sc.start,
                m.Document.deleted_at.is_(None),
                m.Document.vehicle_id == vehicle.id
                if vehicle.type == "SKID_TANK"
                else m.Document.company_id == vehicle.company_id,
            )
        )
        came = m.Attempt(
            lane_id=lane.id,
            started_at=sc.start,
            ended_at=sc.start,
            outcome="PASSED",
            vehicle_id=vehicle.id,
        )
        s.add(came)
        await s.flush()
        visit = m.Visit(
            site_id=site.id,
            flow="RECEIVING" if vehicle.type == "SKID_TANK" else "DISPATCH",
            vehicle_id=vehicle.id,
            document_id=doc.id if doc else None,
            in_attempt_id=came.id,
            gate_in_at=sc.start,
            state="IN_SITE",
        )
        s.add(visit)
        if doc is not None:
            doc.status = "IN_USE"
        await s.flush()
        s.add_all(_recorded(inside, visit.id, sc.start))
        return visit.id


def _recorded(inside: Inside, visit_id: uuid.UUID, at: datetime) -> list[m.Base]:
    rows: list[m.Base] = []
    if inside.unloading:
        reading = {"pressure_kgcm2": 7.2, "temp_c": 29.5, "source": "MANUAL", "ts": at}
        rows += [
            m.UnloadingParam(visit_id=visit_id, phase="START", level_pct=85.0, **reading),
            m.UnloadingParam(visit_id=visit_id, phase="END", level_pct=12.5, **reading),
        ]
    if inside.qc:
        sample = [{"weight_kg": 8.0, "leak_ok": True}]
        rows.append(
            m.QcSampling(
                visit_id=visit_id,
                samples=sample,
                agent_rep_name="Wakil agen",
                signature_ref="signatures/scenario.png",
            )
        )
    return rows


async def _outcome(run: _Run, given: uuid.UUID | None) -> Outcome:
    sc, controller = run.sc, run.controllers[run.sc.lane]
    async with run.sessions() as s:
        lane = await repo.lane_by_code(s, run.cfg.site.code, sc.lane)
        assert lane is not None
        attempt = await s.scalar(
            select(m.Attempt)
            .where(m.Attempt.lane_id == lane.id, m.Attempt.started_at >= sc.start)
            .order_by(m.Attempt.started_at.desc(), m.Attempt.id.desc())
            .limit(1)
        )
        visit = await _visit(s, attempt, given)
        tx, doc = None, None
        if visit is not None:
            tx = await s.scalar(select(m.Transaction).where(m.Transaction.visit_id == visit.id))
            doc = await s.get(m.Document, visit.document_id) if visit.document_id else None
        holds = await _holds(s, attempt)
    flags = attempt.flags if attempt and attempt.ended_at else list(controller.machine.flags)
    return Outcome(
        final_state=controller.machine.state,
        barrier_opened=any(b.state == "open" for b in run.barrier),
        visit=VisitSeen(state=visit.state, flow=visit.flow) if visit else None,
        flags=list(flags),
        holds=holds,
        outcome=attempt.outcome if attempt else None,
        transaction=_seen(tx) if tx else None,
        alerts=[a.code for a in run.alerts],
        document_status=doc.status if doc else None,
        states={k: str(c.machine.state) for k, c in run.controllers.items()},
    )


async def _visit(
    s: AsyncSession, attempt: m.Attempt | None, given: uuid.UUID | None
) -> m.Visit | None:
    if attempt is not None:
        by_attempt = or_(m.Visit.in_attempt_id == attempt.id, m.Visit.out_attempt_id == attempt.id)
        if (visit := await s.scalar(select(m.Visit).where(by_attempt))) is not None:
            return visit
    return await s.get(m.Visit, given) if given else None


async def _holds(s: AsyncSession, attempt: m.Attempt | None) -> list[str]:
    if attempt is None:
        return []
    steps = await s.scalars(
        select(m.GateEvent)
        .where(m.GateEvent.attempt_id == attempt.id, m.GateEvent.type == "STATE_CHANGE")
        .order_by(m.GateEvent.ts, m.GateEvent.id)
    )
    return [e.payload["reason"] for e in steps if e.payload.get("to") == "HOLD"]


def _seen(tx: m.Transaction) -> TransactionSeen:
    variance = float(tx.variance) if tx.variance is not None else None
    return TransactionSeen(kind=tx.kind, qty=float(tx.qty), variance=variance)


def _drain(sub: Subscription[Any]) -> list[Any]:
    out = []
    while not sub.empty():
        out.append(sub.get_nowait())
    return out

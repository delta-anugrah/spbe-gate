"""Queries the orchestrator and the API need (SPEC-EDGE §4, SPEC-DATA)."""

import uuid
from dataclasses import dataclass

from sqlalchemy import ColumnElement, case, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from spbe_edge.db.models import (
    AUDIO_OUTPUTS,
    EVENT_LOG,
    FACILITY_READY,
    GATE_SWITCHES,
    LANE_MODES,
    PLATE_FROM_RFID,
    SOP_SWITCHES,
    VOICE_SPEED,
    VOICE_SPEEDS,
    AnprCamera,
    AudioOutput,
    BarrierRule,
    Company,
    Crew,
    Document,
    GateSetting,
    Lane,
    LaneMode,
    RfidAntenna,
    RfidReader,
    RfidTag,
    Site,
    Vehicle,
    Visit,
)


@dataclass(frozen=True)
class AntennaSetup:
    antenna: int
    lane: str | None  # the lane's code; None: a registration desk
    min_rssi: float


@dataclass(frozen=True)
class ReaderSetup:
    code: str
    driver: str
    host: str
    port: int
    antennas: tuple[AntennaSetup, ...]
    # electron_tcp's settings (migration 0035); the other drivers ignore them
    power_dbm: int = 30
    beep: bool = True
    freq_min_ch: int = 0
    freq_max_ch: int = 11
    scan_time: int = 3  # x100 ms
    strength_window_s: float = 2.0


async def rfid_setup(s: AsyncSession) -> list[ReaderSetup]:
    """The enabled readers set on the Reader RFID page, each with its antennas and their lanes."""
    readers = await s.scalars(
        select(RfidReader).where(RfidReader.enabled, RfidReader.deleted_at.is_(None))
    )
    rows = await s.execute(
        select(RfidAntenna.reader_id, RfidAntenna.antenna, Lane.code, RfidAntenna.min_rssi)
        .outerjoin(Lane, (Lane.id == RfidAntenna.lane_id) & Lane.deleted_at.is_(None))
        .order_by(RfidAntenna.antenna)
    )
    antennas: dict[uuid.UUID, list[AntennaSetup]] = {}
    for reader_id, antenna, lane, min_rssi in rows:
        antennas.setdefault(reader_id, []).append(AntennaSetup(antenna, lane, min_rssi))
    return [
        ReaderSetup(
            r.code,
            r.driver,
            r.host,
            r.port,
            tuple(antennas.get(r.id, [])),
            r.power_dbm,
            r.beep,
            r.freq_min_ch,
            r.freq_max_ch,
            r.scan_time,
            r.strength_window_s,
        )
        for r in readers
    ]


async def anpr_setup(s: AsyncSession) -> list[tuple[str, AnprCamera]]:
    """The enabled plate cameras set on the Kamera ANPR page, with their lane's code."""
    rows = await s.execute(
        select(Lane.code, AnprCamera)
        .join(Lane, Lane.id == AnprCamera.lane_id)
        .where(AnprCamera.enabled, AnprCamera.deleted_at.is_(None), Lane.deleted_at.is_(None))
        .order_by(AnprCamera.code)
    )
    return [(lane, cam) for lane, cam in rows]


async def move_device(
    s: AsyncSession, table: type[RfidReader] | type[AnprCamera], code: str, old: str, new: str
) -> None:
    """The device finder found it at new: only while the row still says old (the page may have
    changed it meanwhile); updated_by None, as the edge made the change."""
    await s.execute(
        update(table)
        .where(table.code == code, table.host == old, table.deleted_at.is_(None))
        .values(host=new, updated_by=None)
    )


async def site_by_code(s: AsyncSession, code: str) -> Site | None:
    return await s.scalar(select(Site).where(Site.code == code, Site.deleted_at.is_(None)))


async def lane_by_code(s: AsyncSession, site_code: str, lane_code: str) -> Lane | None:
    return await s.scalar(
        select(Lane)
        .join(Site, Site.id == Lane.site_id)
        .where(Site.code == site_code, Lane.code == lane_code, Lane.deleted_at.is_(None))
    )


def _usable_vehicle(blocked: bool) -> list[ColumnElement[bool]]:
    alive: list[ColumnElement[bool]] = [Vehicle.deleted_at.is_(None)]
    return alive if blocked else [*alive, Vehicle.status == "ACTIVE"]


async def vehicle_by_epc(s: AsyncSession, epc: str, *, blocked: bool = False) -> Vehicle | None:
    """Vehicle of an ACTIVE tag; deleted vehicles don't resolve, nor blocked ones unless asked
    for (the gate names a blocked vehicle, then refuses it)."""
    return await s.scalar(
        select(Vehicle)
        .join(RfidTag, RfidTag.vehicle_id == Vehicle.id)
        .where(RfidTag.epc == epc, RfidTag.status == "ACTIVE", RfidTag.deleted_at.is_(None))
        .where(*_usable_vehicle(blocked))
    )


async def vehicle_by_plate_key(
    s: AsyncSession, plate_key: str, *, blocked: bool = False
) -> Vehicle | None:
    q = select(Vehicle).where(Vehicle.plate_key == plate_key, *_usable_vehicle(blocked))
    return await s.scalar(q)


TAKEN = "~"  # in the key of a local row a cloud row took over (sync/inbox_master.py)


async def company_inactive(s: AsyncSession, vehicle: Vehicle) -> bool:
    """Its company is Nonaktif (or deleted) on the cloud; for a taken-over duplicate, the company
    now holding its code (unique, and the cloud's codes carry no TAKEN)."""
    code = select(func.split_part(Company.code, TAKEN, 1)).where(Company.id == vehicle.company_id)
    q = select(Company.id).where(
        Company.code == code.scalar_subquery(), Company.deleted_at.is_not(None)
    )
    return await s.scalar(q) is not None


async def document_by_number(
    s: AsyncSession, type_: str, number: str, *, lock: bool = False
) -> Document | None:
    """The live document a typed number names (migration 0013's key: spaces folded, case folded).
    The unconflicted live one wins, then a live conflict row (the gate keeper must see the clash),
    then a cancelled one (so the gate can say so). `lock`: FOR UPDATE, so two lanes binding one
    number take turns."""
    key = func.documents_number_key(type_, number)
    cancelled = Document.status == "CANCELLED"
    rank = case(  # smaller wins
        (~Document.conflict & ~cancelled, 0),
        (Document.conflict & ~cancelled, 1),
        (~Document.conflict, 2),
        else_=3,
    )
    q = select(Document).where(Document.number_key == key, Document.deleted_at.is_(None))
    q = q.order_by(rank, Document.valid_from.desc(), Document.id).limit(1)
    return await s.scalar(q.with_for_update() if lock else q)


CREW_CODE_PREFIX = {"AMT": "AMT", "DRIVER": "DRV"}


async def next_crew_code(s: AsyncSession, role: str) -> str:
    """The role's next free code, AMT-001 then AMT-002 (a gate enrolment or a cloud crew)."""
    prefix = CREW_CODE_PREFIX[role]
    codes = await s.scalars(select(Crew.code).where(Crew.code.like(f"{prefix}-%")))
    numbers = [int(n) for c in codes if (n := c.rsplit("-", 1)[1]).isdigit()]
    return f"{prefix}-{max(numbers, default=0) + 1:03d}"


async def candidate_crews(s: AsyncSession, *, vehicle: Vehicle) -> list[Crew]:
    """Who may drive it: the active crews of its own company, AMTs for a skid tank, drivers
    otherwise. A crew drives any truck of its company and no other (Abel 2026-12-17: no truck
    links any more, a crew of another company is not a candidate, so its face holds the truck)."""
    role = "AMT" if vehicle.type == "SKID_TANK" else "DRIVER"
    q = select(Crew).where(
        Crew.status == "ACTIVE",
        Crew.deleted_at.is_(None),
        Crew.role == role,
        Crew.company_id == vehicle.company_id,
    )
    return list(await s.scalars(q.order_by(Crew.code)))


async def facility_ready(s: AsyncSession) -> bool:
    """The Manager's facility switch (SOP 6.1.5); never set reads as not ready."""
    q = select(GateSetting.enabled).where(GateSetting.key == FACILITY_READY)
    return bool(await s.scalar(q))


async def event_log_on(s: AsyncSession) -> bool:
    """Whether the gate's events are recorded (Setelan Gate); not one of gate_switches."""
    q = select(GateSetting.enabled).where(GateSetting.key == EVENT_LOG)
    return bool(await s.scalar(q))


async def open_visit(s: AsyncSession, vehicle_id: uuid.UUID) -> Visit | None:
    return await s.scalar(
        select(Visit)
        .where(Visit.vehicle_id == vehicle_id, Visit.state == "IN_SITE", Visit.deleted_at.is_(None))
        .order_by(Visit.gate_in_at.desc())
        .limit(1)
    )


async def gate_switches(s: AsyncSession) -> dict[str, bool]:
    """The optional gate checks the Developer switched on; a missing row is off
    (0036 made plate_from_rfid's)."""
    on = set(await s.scalars(select(GateSetting.key).where(GateSetting.enabled)))
    return {key: key in on for key in (*GATE_SWITCHES, *SOP_SWITCHES, PLATE_FROM_RFID)}


async def barrier_rules(s: AsyncSession) -> dict[str, str]:
    """Which barriers open per vehicle type, as the Developer set them; a missing type is both."""
    rows = await s.execute(select(BarrierRule.vehicle_type, BarrierRule.barriers))
    return {vehicle_type: barriers for vehicle_type, barriers in rows}


async def audio_output(s: AsyncSession) -> str:
    """Where the voice clips play: 'tablet', 'gate' or 'both'; no row or a bad value: tablet."""
    output = await s.scalar(select(AudioOutput.output))
    return output if output in AUDIO_OUTPUTS else "tablet"


async def lane_mode(s: AsyncSession, lane_id: str) -> str:
    """The lane's gate mode (migration 0037): AUTO or MANUAL; no row or a bad value: AUTO."""
    mode = await s.scalar(select(LaneMode.mode).where(LaneMode.lane_id == lane_id))
    return mode if mode in LANE_MODES else "AUTO"


async def save_lane_mode(s: AsyncSession, lane_id: str, mode: str, by: uuid.UUID | None) -> None:
    row = {"lane_id": lane_id, "mode": mode, "updated_by": by}
    q = insert(LaneMode).values(**row)
    await s.execute(
        q.on_conflict_do_update(index_elements=["lane_id"], set_={**row, "updated_at": func.now()})
    )


async def voice_speed(s: AsyncSession) -> int:
    """The tablet's clip playback speed in percent; no row or a bad value: the default."""
    speed = await s.scalar(select(AudioOutput.speed))
    return speed if speed in VOICE_SPEEDS else VOICE_SPEED

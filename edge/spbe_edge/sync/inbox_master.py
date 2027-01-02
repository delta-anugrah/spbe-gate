"""Master data made on the cloud by Pertamina MOR (companies, vehicles, crews, RFID tags), pulled
page by page by agen-lokasi from `bpt.spbe.tarik_master` and stored here (SPEC-SYNC-BPT, master).

Rows arrive in cloud-modified order, so a plain upsert by id makes the later one win. Inactive,
blocked and deleted rows are stored as such: the gate must learn a deactivation. Rows the gate made
itself and the cloud never names stay as they are.

Natural keys (companies.code, vehicles.plate_key, rfid_tags.epc) are unique here. When a live
cloud row brings a key a local row with another id already holds (a company typed on the tablet
before the pull existed), the cloud row takes it over: its children (vehicles, crews, documents,
visits, tags, ...) are repointed to the cloud id and the local row is retired, soft-deleted with
its key renamed `<key>~<id>`. A hard delete is refused on these tables (migration 0008), and an
id mapping would have to be applied by every reader. A retired row stays retired when the cloud
sends it again (the cloud still holds this SPBE's gate-made copy), so two rows never swap the key
back and forth. A deleted cloud row never takes a key from a live one: it is parked as `<key>#<id>`.

The cloud already has what it sent, so the writes set `spbe.dari_awan` and queue no outbox row."""

import logging
import re
import uuid
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Any, Literal
from zoneinfo import ZoneInfo

from pydantic import AwareDatetime, BaseModel, Field, field_validator
from sqlalchemy import func, select, text, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from spbe_edge.db import models as m
from spbe_edge.db.repo import TAKEN, next_crew_code
from spbe_edge.sync.inbox_dokumen import Moment, stub_company

log = logging.getLogger(__name__)
MAX_ROWS = 500
PARKED = "#"  # a cloud row kept off a live row's key: deleted, or about to get its new one
TAG_STATUS = {"ACTIVE": "ACTIVE", "LOST": "LOST", "REPLACED": "REVOKED"}
# link tables whose unique pair could repeat when two rows merge into one
LINKS = {
    ("crew_vehicle_links", "vehicle_id"): "crew_id",
    ("site_company_links", "company_id"): "site_id",
}
_IDENT = re.compile(r"[a-z_][a-z0-9_]*")

Name = Annotated[str, Field(min_length=1, max_length=140)]
Label = Annotated[str | None, Field(default=None, max_length=140)]
Mor = Annotated[str, Field(min_length=1, max_length=20)]
Hex = Annotated[str, Field(pattern=r"^[0-9A-F]{8,64}$")]


class Perusahaan(BaseModel):
    id: uuid.UUID
    mor: Mor
    code: str = Field(pattern=r"^[A-Za-z0-9._-]{1,20}$")
    nama: Name
    kind: Literal["TRANSPORTER", "AGENT"]
    status: Literal["ACTIVE", "INACTIVE"]
    deleted_at: Moment | None = None


class Kendaraan(BaseModel):
    id: uuid.UUID
    mor: Mor
    plate_display: str = Field(min_length=1, max_length=20)
    plate_key: str = Field(pattern=r"^[A-Z0-9]{1,20}$")
    type: Literal["SKID_TANK", "AGENT_TRUCK", "OWNER"]
    company_id: uuid.UUID
    company_code: Label
    company_name: Label
    capacity_kg: Decimal | None = Field(default=None, ge=0, max_digits=14, decimal_places=3)
    capacity_cylinders: int | None = Field(default=None, ge=0, le=1_000_000)
    status: Literal["ACTIVE", "BLOCKED"]
    deleted_at: Moment | None = None


class Awak(BaseModel):
    id: uuid.UUID
    mor: Mor
    nama: Name
    role: Literal["AMT", "DRIVER"]
    company_id: uuid.UUID
    company_name: Label
    vehicle_id: uuid.UUID | None = None  # legacy: a crew drives any truck of its company
    plate: Label
    status: Literal["ACTIVE", "INACTIVE"]
    consent_at: datetime | None = None  # the cloud sends it naive, in the site's zone
    deleted_at: Moment | None = None

    @field_validator("consent_at")
    @classmethod
    def _bounded(cls, v: datetime | None) -> datetime | None:
        if v is not None and not 2000 <= v.year < 2200:
            raise ValueError("consent_at out of range")
        return v


class Tag(BaseModel):
    id: uuid.UUID
    mor: Mor
    vehicle_id: uuid.UUID
    plate: Label
    tid: Hex | None = None  # the gate keys a truck by EPC; the reader does not report the TID
    epc: Hex
    status: Literal["ACTIVE", "LOST", "REPLACED"]
    didaftar_pada: Moment | None = None
    didaftar_oleh: Label
    perangkat: Label
    pensiun_pada: Moment | None = None
    alasan_pensiun: Annotated[str | None, Field(default=None, max_length=500)]
    # the truck's side it is stuck on; absent (an older cloud): the stored side stays
    sisi: Literal["SOPIR", "KENEK"] | None = None

    @field_validator("sisi", mode="before")
    @classmethod
    def _blank(cls, v: object) -> object:
        return None if v == "" else v  # Frappe sends a blank Select as ""


class Amplop(BaseModel):
    """The envelope; a bad envelope is 400, a bad row 422 (`Halaman`)."""

    mor: Mor
    perusahaan: list[Any]
    kendaraan: list[Any]
    awak: list[Any]
    tag: list[Any]
    waktu_server: AwareDatetime
    setelan: Any = None  # C2, optional: a malformed one is ignored, never refuses the page

    def jumlah(self) -> int:
        return len(self.perusahaan) + len(self.kendaraan) + len(self.awak) + len(self.tag)


class Halaman(BaseModel):
    perusahaan: list[Perusahaan]
    kendaraan: list[Kendaraan]
    awak: list[Awak]
    tag: list[Tag]
    waktu_server: AwareDatetime


def daftar_tablet(setelan: Any) -> bool | None:
    """The cloud's "Daftar dari tablet" from the envelope's `setelan`; None: none sent (an older
    agent or cloud) or malformed, so the stored value stays."""
    if setelan is None:
        return None
    value = setelan.get("daftar_tablet") if isinstance(setelan, dict) else None
    if isinstance(value, bool):
        return value
    log.warning("inbox master: setelan ignored, not {daftar_tablet: bool}")
    return None


async def simpan_setelan(s: AsyncSession, on: bool) -> None:
    """Stores the switch (gate_settings tablet_register); a value already stored is not rewritten,
    so updated_at says when the cloud last changed it."""
    await s.execute(
        pg_insert(m.GateSetting)
        .values(key=m.TABLET_REGISTER, enabled=on)
        .on_conflict_do_update(
            index_elements=["key"],
            set_={"enabled": on, "updated_at": func.now(), "updated_by": None},
            where=m.GateSetting.enabled.is_distinct_from(on),
        )
    )


async def _repoint(s: AsyncSession, table: str, old: uuid.UUID, new: uuid.UUID) -> None:
    """Every foreign key pointing at `table`.old now points at new."""
    refs = await s.execute(
        text(
            "SELECT c.conrelid::regclass::text, a.attname FROM pg_constraint c "
            "JOIN pg_attribute a ON a.attrelid = c.conrelid AND a.attnum = ANY(c.conkey) "
            "WHERE c.contype = 'f' AND c.confrelid = CAST(:t AS regclass)"
        ),
        {"t": table},
    )
    for child, col in refs.all():
        if not (_IDENT.fullmatch(child) and _IDENT.fullmatch(col)):
            raise RuntimeError(f"unexpected identifier {child}.{col}")
        if other := LINKS.get((child, col)):
            await s.execute(
                text(
                    f"DELETE FROM {child} WHERE {col} = :old AND {other} IN "  # noqa: S608
                    f"(SELECT {other} FROM {child} WHERE {col} = :new)"
                ),
                {"old": old, "new": new},
            )
        await s.execute(
            text(f"UPDATE {child} SET {col} = :new WHERE {col} = :old"),  # noqa: S608
            {"old": old, "new": new},
        )


async def _release(
    s: AsyncSession, model: type[m.Company] | type[m.Vehicle], col: str, keys: dict[uuid.UUID, str]
) -> None:
    """Park the keys this page changes before any row is written: in a swap, or a key given on,
    the next owner would else find its old holder and take that whole row over."""
    stored = getattr(model, col)
    rows = await s.execute(select(model.id, stored).where(model.id.in_(keys)))
    for row_id, key in rows.all():
        if key != keys[row_id] and TAKEN not in key:
            parked = f"{key}{PARKED}{row_id.hex[:12]}"
            await s.execute(update(model).where(model.id == row_id).values({col: parked}))


async def _put(
    s: AsyncSession,
    model: type[m.Company] | type[m.Vehicle] | type[m.RfidTag],
    row_id: uuid.UUID,
    key_col: str,
    values: dict[str, Any],
) -> bool:
    """Upsert one row keyed by a unique natural key; False when skipped (a retired local row)."""
    key = values[key_col]
    col = getattr(model, key_col)
    stored_key = await s.scalar(select(col).where(model.id == row_id))
    if stored_key is not None and TAKEN in stored_key:
        log.info("inbox master: %s %s was taken over, stays retired", model.__tablename__, row_id)
        return False
    holder = await s.scalar(select(model.id).where(col == key, model.id != row_id))
    live = values.get("deleted_at") is None
    if holder and live:
        retire: dict[str, Any] = {key_col: f"{key}{TAKEN}{holder.hex[:12]}"}
        if model is m.RfidTag:
            retire["status"] = "REVOKED"
        await s.execute(
            update(model)
            .where(model.id == holder)
            .values(**retire, deleted_at=func.coalesce(model.deleted_at, func.now()))
        )
        log.info("inbox master: %s %s takes over %s", model.__tablename__, row_id, holder)
    elif holder:
        values = values | {key_col: f"{key}{PARKED}{row_id.hex[:12]}"}
    if stored_key is None:
        await s.execute(pg_insert(model).values(id=row_id, **values))
    else:
        await s.execute(update(model).where(model.id == row_id).values(**values))
    if holder and live:
        await _repoint(s, model.__tablename__, holder, row_id)
    return True


async def _crew(s: AsyncSession, a: Awak, zone: ZoneInfo) -> None:
    await stub_company(
        s, a.company_id, None, a.company_name, "TRANSPORTER" if a.role == "AMT" else "AGENT"
    )
    consent = a.consent_at
    if consent is not None and consent.tzinfo is None:
        consent = consent.replace(tzinfo=zone)
    values: dict[str, Any] = {
        "name": a.nama,
        "role": a.role,
        "company_id": a.company_id,
        "status": a.status,
        "deleted_at": a.deleted_at,
    }
    if consent is not None:  # an empty one never wipes the consent given at the gate
        values["consent_at"] = consent
    if await s.scalar(select(m.Crew.id).where(m.Crew.id == a.id)):
        await s.execute(update(m.Crew).where(m.Crew.id == a.id).values(**values))
    else:
        code = await next_crew_code(s, a.role)  # the cloud names no code; the gate shows one
        await s.execute(pg_insert(m.Crew).values(id=a.id, code=code, **values))


async def terapkan(s: AsyncSession, page: Halaman) -> None:
    """Store one page inside the caller's transaction, parents first."""
    zone_name = await s.scalar(
        select(m.Site.timezone)
        .where(m.Site.deleted_at.is_(None))
        .order_by(m.Site.created_at)
        .limit(1)
    )
    if zone_name is None:
        raise LookupError("no site")
    await s.execute(text("SELECT set_config('spbe.dari_awan', 'on', true)"))
    await _release(s, m.Company, "code", {p.id: p.code for p in page.perusahaan})
    await _release(s, m.Vehicle, "plate_key", {k.id: k.plate_key for k in page.kendaraan})
    for p in page.perusahaan:
        gone = p.deleted_at or (page.waktu_server if p.status == "INACTIVE" else None)
        values: dict[str, Any] = {
            "code": p.code,
            "name": p.nama,
            "kind": p.kind,
            "deleted_at": gone,
        }
        await _put(s, m.Company, p.id, "code", values)
    for k in page.kendaraan:
        kind = "TRANSPORTER" if k.type == "SKID_TANK" else "AGENT"
        await stub_company(s, k.company_id, k.company_code, k.company_name, kind)
        values = {
            "plate_display": k.plate_display,
            "plate_key": k.plate_key,
            "type": k.type,
            "company_id": k.company_id,
            "capacity_kg": k.capacity_kg or None,  # Frappe sends an empty number as 0
            "capacity_cylinders": k.capacity_cylinders or None,
            "status": k.status,
            "deleted_at": k.deleted_at,
        }
        await _put(s, m.Vehicle, k.id, "plate_key", values)
    for a in page.awak:
        await _crew(s, a, ZoneInfo(zone_name))
    for t in page.tag:
        if not await s.scalar(select(m.Vehicle.id).where(m.Vehicle.id == t.vehicle_id)):
            # e.g. a truck another SPBE made: the cloud sends tags MOR-wide, trucks per SPBE
            log.info("inbox master: tag %s skipped, vehicle %s not here", t.id, t.vehicle_id)
            continue
        values = {
            "epc": t.epc,
            "vehicle_id": t.vehicle_id,
            "status": TAG_STATUS[t.status],
            "issued_at": t.didaftar_pada,
            "deleted_at": None,
            "cloud_confirmed_at": func.now(),  # it came from the cloud: never uploaded again
        }
        if "sisi" in t.model_fields_set:
            values["side"] = t.sisi
        await _put(s, m.RfidTag, t.id, "epc", values)

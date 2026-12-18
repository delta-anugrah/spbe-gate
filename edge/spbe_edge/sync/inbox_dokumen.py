"""SPA/LO issued in the cloud, pulled page by page by agen-lokasi and stored here (plan
2026-12-15-spa-lo-dari-cloud, cloud contract section 4.8 + the pull's extras).

Rules per item: an unknown id is inserted; a known one changes only when the item's `updated_at`
is strictly newer; a stored IN_USE or CONSUMED row keeps every field (the gate's barrier decision
stands). Status rank OPEN < CANCELLED < IN_USE < CONSUMED, as the cloud's: a status is never
lowered (a stored CANCELLED stays), and a higher one wins even on an older item. A live number
that is already live on another row is a clash: a local GATE row is flagged `conflict` (the
update is queued; the cloud flags clashes itself), a local CLOUD row makes the item the conflict.
The cloud already has what it sent, so the writes set `spbe.dari_awan` and queue no outbox row."""

import logging
import uuid
from datetime import UTC, datetime
from decimal import Decimal
from typing import Annotated, Any, Literal

from pydantic import AwareDatetime, BaseModel, Field, ValidationError, model_validator
from sqlalchemy import func, select, text, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from spbe_edge.db import models as m
from spbe_edge.text import REASON_MIN  # same as the table's gate_reason check

log = logging.getLogger(__name__)
KEEP = ("IN_USE", "CONSUMED")
# the cloud's status rank (contract 4.8): never lowered, a higher one wins even on an older item
RANK = {"OPEN": 0, "CANCELLED": 1, "IN_USE": 2, "CONSUMED": 3}
STUB_AT = datetime(2000, 1, 1, tzinfo=UTC)  # keep equal to migration 0013's outbox_isi_awal


# bounded: a time far from today overflows the driver's UTC conversion and stalls the pull
Moment = Annotated[
    AwareDatetime, Field(ge=datetime(2000, 1, 1, tzinfo=UTC), le=datetime(2200, 1, 1, tzinfo=UTC))
]


class Change(BaseModel):
    field: str
    lama: Any = None
    baru: Any = None


class Riwayat(BaseModel):
    id: uuid.UUID
    at: Moment
    by_name: str = Field(max_length=140)
    origin: Literal["CLOUD", "GATE"]
    reason: str = Field(max_length=500)
    changes: list[Change] = []


class Item(BaseModel):
    id: uuid.UUID
    created_at: Moment
    updated_at: Moment
    deleted_at: Moment | None = None
    type: Literal["SPA", "LO"]
    number: str = Field(min_length=1, max_length=50)
    company_id: uuid.UUID
    vehicle_id: uuid.UUID | None = None
    qty: Decimal = Field(ge=0, max_digits=14, decimal_places=3)
    uom: Literal["KG", "CYL"]
    product: str = Field(max_length=140)
    valid_from: Moment
    valid_to: Moment
    status: Literal["OPEN", "IN_USE", "CONSUMED", "CANCELLED"]
    erp_ref: str | None = Field(default=None, max_length=140)
    # display helpers: only used to name a missing company
    company_code: str | None = Field(default=None, max_length=140)
    company_name: str | None = Field(default=None, max_length=140)
    source: Literal["CLOUD", "GATE"] = "CLOUD"
    created_by_name: str | None = Field(default=None, max_length=140)
    reason: str | None = Field(default=None, max_length=500)
    cloud_checked: bool = False
    conflict: bool = False
    riwayat: list[Riwayat] = Field(default=[], max_length=20)

    @model_validator(mode="after")
    def _validity(self) -> "Item":
        if self.valid_to < self.valid_from:
            raise ValueError("valid_to before valid_from")
        if self.source == "GATE" and len((self.reason or "").strip()) < REASON_MIN:
            raise ValueError("a GATE row needs a reason")
        return self


class Halaman(BaseModel):
    """The envelope only: an item is checked on its own (`parse_items`), so one bad item cannot
    block the pull (agen-lokasi keeps its cursor on any non-200)."""

    dokumen: list[Any] = Field(max_length=500)
    waktu_server: AwareDatetime


def has_nul(v: Any) -> bool:
    if isinstance(v, str):
        return "\x00" in v
    if isinstance(v, list):
        return any(has_nul(x) for x in v)
    if isinstance(v, dict):
        return any(has_nul(k) or has_nul(x) for k, x in v.items())
    return False


def parse_items(raw: list[Any]) -> list[Item]:
    """The valid items; an invalid one is skipped and logged by id and field names only."""
    items = []
    for r in raw:
        try:
            if has_nul(r):
                raise ValueError("NUL character")
            items.append(Item.model_validate(r))
        except (ValidationError, ValueError) as e:
            ident = r.get("id") if isinstance(r, dict) else None
            try:
                ident = str(uuid.UUID(str(ident)))
            except ValueError:
                ident = None
            fields = (
                sorted({".".join(str(p) for p in x["loc"]) for x in e.errors()})
                if isinstance(e, ValidationError)
                else ["nul"]
            )
            log.warning("inbox documents: item %s skipped, invalid: %s", ident, ", ".join(fields))
    return items


async def _dari_awan(s: AsyncSession, on: bool) -> None:
    await s.execute(
        text("SELECT set_config('spbe.dari_awan', :v, true)"), {"v": "on" if on else ""}
    )


async def stub_company(
    s: AsyncSession, company_id: uuid.UUID, code: str | None, name: str | None, kind: str
) -> None:
    """A referenced company must exist (FK). A master pull may not have brought it yet: store a
    stub under the same id, which the master data overwrites later. Its clock is the sentinel
    STUB_AT: the cloud's newest-wins always prefers the real row, and outbox_isi_awal never
    queues it."""
    if await s.get(m.Company, company_id):
        return
    code = code or f"CLOUD-{company_id.hex[:8]}"
    if await s.scalar(select(m.Company.id).where(m.Company.code == code)):
        code = f"CLOUD-{company_id.hex[:12]}"
    s.add(
        m.Company(
            id=company_id,
            code=code,
            name=name or code,
            created_at=STUB_AT,
            updated_at=STUB_AT,
            kind=kind,
        )
    )
    await s.flush()


async def _company(s: AsyncSession, it: Item) -> None:
    kind = "AGENT" if it.type == "LO" else "TRANSPORTER"
    await stub_company(s, it.company_id, it.company_code, it.company_name, kind)


async def _clash(
    s: AsyncSession, doc_id: uuid.UUID, type_: str, number: str, status: str, deleted: bool
) -> m.Document | None:
    """The other live, unconflicted row with this number (the caller checks that it is live too)."""
    if deleted or status == "CANCELLED":
        return None
    return await s.scalar(
        select(m.Document).where(
            m.Document.number_key == func.documents_number_key(type_, number),
            m.Document.id != doc_id,
            m.Document.conflict.is_(False),
            m.Document.deleted_at.is_(None),
            m.Document.status != "CANCELLED",
        )
    )


async def _apply(s: AsyncSession, it: Item, site_id: uuid.UUID) -> None:
    stored = await s.get(m.Document, it.id)
    if stored and it.updated_at <= stored.updated_at:
        if stored.status not in KEEP and RANK[it.status] > RANK[stored.status]:
            # an older item still raises the status; nothing else moves
            await s.execute(
                update(m.Document).where(m.Document.id == it.id).values(status=it.status)
            )
            await s.refresh(stored)
        return
    if stored and stored.status in KEEP:
        # the barrier decision stands; conflict follows the cloud, kept while a live row clashes
        keep = it.conflict or bool(
            await _clash(s, stored.id, stored.type, stored.number, stored.status, False)
        )
        await s.execute(
            update(m.Document)
            .where(m.Document.id == it.id)
            .values(conflict=keep, updated_at=it.updated_at)
        )
        await s.refresh(stored)
        return
    status: str = it.status
    if stored and RANK[status] < RANK[stored.status]:
        status = stored.status  # a stored CANCELLED is never reopened
    conflict = it.conflict
    other = (
        None
        if conflict
        else await _clash(s, it.id, it.type, it.number, status, it.deleted_at is not None)
    )
    if other and other.source == "GATE":
        # queued without `conflict`: the cloud flags the clash itself (spbe.tandai_bentrok)
        await _dari_awan(s, False)
        await s.execute(update(m.Document).where(m.Document.id == other.id).values(conflict=True))
        await _dari_awan(s, True)
    elif other:
        conflict = True
    await _company(s, it)
    vehicle = it.vehicle_id  # a vehicle the master data has not brought yet is left empty
    if vehicle and not await s.get(m.Vehicle, vehicle):
        vehicle = None
    values: dict[str, Any] = {
        "type": it.type,
        "number": it.number,
        "company_id": it.company_id,
        "vehicle_id": vehicle,
        "qty": it.qty,
        "uom": it.uom,
        "product": it.product,
        "valid_from": it.valid_from,
        "valid_to": it.valid_to,
        "status": status,
        "erp_ref": it.erp_ref,
        "source": it.source,
        "created_by_name": it.created_by_name,
        "reason": it.reason,
        "cloud_checked": it.cloud_checked,
        "conflict": conflict,
        "updated_at": it.updated_at,
        "deleted_at": it.deleted_at,
    }
    if stored:
        await s.execute(update(m.Document).where(m.Document.id == it.id).values(**values))
        await s.refresh(stored)
    else:
        s.add(m.Document(id=it.id, site_id=site_id, created_at=it.created_at, **values))
        await s.flush()


async def _riwayat(s: AsyncSession, it: Item) -> None:
    for h in it.riwayat:
        await s.execute(
            pg_insert(m.DocumentEdit)
            .values(
                id=h.id,
                document_id=it.id,
                at=h.at,
                by_name=h.by_name,
                origin=h.origin,
                reason=h.reason,
                changes=[c.model_dump() for c in h.changes],
            )
            .on_conflict_do_nothing(index_elements=["id"])
        )


async def terapkan(s: AsyncSession, items: list[Item], waktu_server: datetime) -> int:
    """Store one page inside the caller's transaction; returns the items received (not the rows
    changed), so re-applying a page answers the same count. `waktu_server` is the cloud's clock,
    kept only as a sanity check of the body: `docs_pulled_at` is this PC's own now()."""
    site_id = await s.scalar(
        select(m.Site.id).where(m.Site.deleted_at.is_(None)).order_by(m.Site.created_at).limit(1)
    )
    if site_id is None:
        raise LookupError("no site")
    await _dari_awan(s, True)
    for it in items:
        await _apply(s, it, site_id)
        await _riwayat(s, it)
    await s.execute(
        pg_insert(m.SyncState)
        .values(key="docs_pulled_at", value=datetime.now(UTC).isoformat())
        .on_conflict_do_update(
            index_elements=["key"],
            set_={"value": datetime.now(UTC).isoformat(), "updated_at": func.now()},
        )
    )
    return len(items)

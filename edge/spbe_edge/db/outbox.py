"""The outbox (SPEC-EDGE §8): each row the edge writes for central goes up as one outbox event, in
the same DB transaction as the row. kind = its table, payload = its columns as they now stand, so
central upserts the row by its id; the event_id keeps a resend idempotent."""

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import inspect
from sqlalchemy.ext.asyncio import AsyncSession

from spbe_edge.db.models import Base, Outbox


async def enqueue(s: AsyncSession, *rows: Base) -> None:
    await s.flush()
    for row in rows:
        await s.refresh(row)  # the DB's defaults (created_at, empty flags) go out too
        s.add(Outbox(kind=row.__tablename__, payload=_columns(row)))


def _columns(row: Base) -> dict[str, object]:
    return {c.key: _json(getattr(row, c.key)) for c in inspect(row).mapper.column_attrs}


def _json(value: object) -> object:
    if isinstance(value, uuid.UUID | Decimal):
        return str(value)  # Decimal as text: kg and cylinders stay exact
    if isinstance(value, datetime | date):
        return value.isoformat()
    return value

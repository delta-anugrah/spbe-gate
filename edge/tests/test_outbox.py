"""The outbox (SPEC-EDGE §8): a row for central goes up as one outbox event, written in the same DB
transaction as the row itself."""

from datetime import UTC, datetime
from decimal import Decimal

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from spbe_edge.db import models as m
from spbe_edge.db.outbox import enqueue

T0 = datetime(2026, 11, 4, 3, 0, tzinfo=UTC)
Sessions = async_sessionmaker[AsyncSession]


async def test_a_row_goes_out_as_it_now_stands(db: Sessions) -> None:
    async with db() as s, s.begin():
        lane = await s.scalar(select(m.Lane).where(m.Lane.code == "IN-1"))
        assert lane is not None
        attempt = m.Attempt(lane_id=lane.id, started_at=T0)
        s.add(attempt)
        await enqueue(s, attempt)

    async with db() as s:
        sent = await s.scalar(select(m.Outbox))
    assert sent is not None
    assert (sent.kind, sent.sent_at, sent.attempts) == ("attempts", None, 0)
    assert sent.payload["id"] == str(attempt.id)
    assert sent.payload["started_at"] == T0.isoformat()
    assert sent.payload["flags"] == []  # the DB's default
    assert sent.payload["outcome"] is None


async def test_amounts_go_out_exact(db: Sessions) -> None:
    async with db() as s, s.begin():
        doc = await s.scalar(select(m.Document).where(m.Document.type == "SPA"))
        assert doc is not None
        await enqueue(s, doc)
        payload = await s.scalar(select(m.Outbox.payload))

    assert payload is not None and Decimal(payload["qty"]) == Decimal("15000")


async def test_no_row_no_event(db: Sessions) -> None:
    with pytest.raises(RuntimeError):
        async with db() as s, s.begin():
            lane = await s.scalar(select(m.Lane))
            assert lane is not None
            attempt = m.Attempt(lane_id=lane.id, started_at=T0)
            s.add(attempt)
            await enqueue(s, attempt)
            raise RuntimeError("the change fails")

    async with db() as s:
        assert await s.scalar(select(func.count()).select_from(m.Outbox)) == 0

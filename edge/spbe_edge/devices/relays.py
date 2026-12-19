"""The barrier relay numbers the Palang tab saved (table barrier_relays, migration 0024) over
config.yaml's: one place for the edge at start and the technician's io_check."""

import logging

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from spbe_edge.config import Settings
from spbe_edge.db.models import BarrierRelays

log = logging.getLogger(__name__)

Relays = dict[str, tuple[list[int], list[int]]]  # lane id -> (raise, lower)


def rewired(cfg: Settings, relays: Relays) -> Settings:
    """The config with these lanes' relays changed, validated whole (ValidationError if not)."""
    data = cfg.model_dump()
    for lane in data["lanes"]:
        if lane["id"] in relays:
            lane["io"]["barrier_coils"], lane["io"]["close_coils"] = relays[lane["id"]]
    return Settings.model_validate(data)


async def with_saved(cfg: Settings, sessions: async_sessionmaker[AsyncSession]) -> Settings:
    """cfg with the saved numbers; cfg itself when none, the DB is down, or a row no longer fits
    (a lane or module renamed in config.yaml), with a warning."""
    try:
        async with sessions() as s:
            rows = (await s.scalars(select(BarrierRelays))).all()
    except Exception:  # the DB down: config.yaml's numbers, the lanes still run
        log.exception("saved barrier relays unreadable, using config.yaml's")
        return cfg
    lanes = {ln.id for ln in cfg.lanes}
    saved = {r.lane_id: (r.barrier_coils, r.close_coils) for r in rows if r.lane_id in lanes}
    if not saved:
        return cfg
    try:
        new = rewired(cfg, saved)
    except ValidationError:
        log.warning("saved barrier relays %s do not fit config.yaml, ignored", saved, exc_info=True)
        return cfg
    log.info("barrier relays from the Palang tab: %s", saved)
    return new

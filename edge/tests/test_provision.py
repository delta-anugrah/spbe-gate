"""provision (T-51): the PC's Site and lanes on an empty DB, idempotent, another SPBE refused."""

import pytest
from conftest import EDGE
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from spbe_edge.config import Settings, load_config
from spbe_edge.db import repo
from spbe_edge.db.models import Lane, Site
from spbe_edge.provision import Refused, provision


def _cfg(code: str = "SPBE-UJI1", lanes: tuple[str, ...] = ("IN-1", "OUT-1")) -> Settings:
    cfg = load_config(EDGE / "config.example.yaml")
    keep = [ln for ln in cfg.lanes if ln.id in lanes]
    site = cfg.site.model_copy(update={"code": code})
    return cfg.model_copy(update={"site": site, "lanes": keep})


async def _empty(db: async_sessionmaker[AsyncSession]) -> None:
    async with db() as s, s.begin():
        await s.execute(text("TRUNCATE sites CASCADE"))


async def _lanes(s: AsyncSession) -> dict[str, tuple[str, bool]]:
    rows = await s.scalars(select(Lane))
    return {x.code: (x.direction, x.deleted_at is None) for x in rows}


async def test_empty_db_gets_site_and_lanes(db: async_sessionmaker[AsyncSession]) -> None:
    await _empty(db)
    async with db() as s, s.begin():
        r = await provision(s, "SPBE-UJI1", " SPBE Uji Satu ", _cfg())
    assert (r.site, r.lanes, r.removed) == ("SPBE-UJI1", ["IN-1", "OUT-1"], [])
    async with db() as s:
        site = await repo.site_by_code(s, "SPBE-UJI1")
        assert site is not None and (site.name, site.timezone) == ("SPBE Uji Satu", "Asia/Jakarta")
        assert await repo.lane_by_code(s, "SPBE-UJI1", "IN-1") is not None  # what NO_SITE looks up
        assert await _lanes(s) == {"IN-1": ("IN", True), "OUT-1": ("OUT", True)}


async def test_rerun_updates_name_and_follows_lanes(db: async_sessionmaker[AsyncSession]) -> None:
    await _empty(db)
    async with db() as s, s.begin():
        await provision(s, "SPBE-UJI1", "Lama", _cfg())
    async with db() as s, s.begin():
        r = await provision(s, "SPBE-UJI1", "Baru", _cfg(lanes=("IN-1",)))
    assert r.removed == ["OUT-1"]
    async with db() as s, s.begin():
        assert await _lanes(s) == {"IN-1": ("IN", True), "OUT-1": ("OUT", False)}
        await provision(s, "SPBE-UJI1", "Baru", _cfg())  # OUT-1 back in the config: restored
    async with db() as s:
        assert await _lanes(s) == {"IN-1": ("IN", True), "OUT-1": ("OUT", True)}
        assert (await s.scalars(select(Site.name))).all() == ["Baru"]


async def test_other_spbe_refused_untouched(db: async_sessionmaker[AsyncSession]) -> None:
    # the basic seed's site is another SPBE
    with pytest.raises(Refused, match="SPBE lain"):
        async with db() as s, s.begin():
            await provision(s, "SPBE-UJI1", "Uji", _cfg())
    async with db() as s:
        assert await repo.site_by_code(s, "SPBE-UJI1") is None


@pytest.mark.parametrize(
    ("code", "name", "cfg_code", "match"),
    [
        ("../x", "Uji", "../x", "Kode SPBE"),
        ("SPBE-UJI1", "", "SPBE-UJI1", "Nama SPBE"),
        ("SPBE-UJI1", "a\nb", "SPBE-UJI1", "Nama SPBE"),
        ("SPBE-UJI1", "Uji", "SPBE-LAIN", "SPBE_SITE__CODE"),
    ],
)
async def test_bad_input_refused(
    db: async_sessionmaker[AsyncSession], code: str, name: str, cfg_code: str, match: str
) -> None:
    await _empty(db)
    with pytest.raises(Refused, match=match):
        async with db() as s, s.begin():
            await provision(s, code, name, _cfg(cfg_code))

"""`python -m spbe_edge.provision --code K --name N`: the PC's own Site and its lanes, made by the
production installer (deploy/pc-spbe/install.sh, T-51) on an empty DB, so the edge stops answering
503 NO_SITE. The code and name come from the cloud's activation answer (agen-lokasi's loket), the
lanes from the config's `lanes`. Safe to run again: the Site is updated, a lane gone from the config
is soft-deleted, one back in it restored. A DB that already holds another SPBE is refused."""

import argparse
import asyncio
import os
import re
import sys
from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from spbe_edge.config import Settings, load_config
from spbe_edge.db.models import Lane, Site

CODE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,39}")  # agen-lokasi keeps the same shape
NAME_MAX = 140


class Refused(Exception):
    """`str()` is the Indonesian message for the technician."""


@dataclass
class Result:
    site: str
    lanes: list[str]
    removed: list[str]


def check(code: str, name: str, cfg: Settings) -> str:
    if not CODE.fullmatch(code):
        raise Refused(f"Kode SPBE tidak sah: {code!r}.")
    name = name.strip()
    if not (0 < len(name) <= NAME_MAX and name.isprintable()):
        raise Refused(f"Nama SPBE harus 1 sampai {NAME_MAX} karakter.")
    if cfg.site.code != code:  # the controller looks its Site up by the config's code
        raise Refused(f"site.code di config ({cfg.site.code}) bukan {code}: set SPBE_SITE__CODE.")
    return name


async def provision(s: AsyncSession, code: str, name: str, cfg: Settings) -> Result:
    name = check(code, name, cfg)
    sites = (await s.scalars(select(Site).where(Site.deleted_at.is_(None)))).all()
    other = [x.code for x in sites if x.code != code]
    if other:
        raise Refused(f"Database ini sudah berisi SPBE lain ({', '.join(other)}). Tidak diubah.")
    site = next(iter(sites), None) or await s.scalar(select(Site).where(Site.code == code))
    if site is None:
        site = Site(code=code, name=name, timezone=cfg.site.timezone)
        s.add(site)
    site.name, site.timezone, site.deleted_at = name, cfg.site.timezone, None
    await s.flush()

    have = {x.code: x for x in await s.scalars(select(Lane).where(Lane.site_id == site.id))}
    for lc in cfg.lanes:
        lane = have.get(lc.id) or Lane(site_id=site.id, code=lc.id)
        lane.direction, lane.purpose, lane.deleted_at = lc.direction, lc.purpose, None
        s.add(lane)
    wanted = {lc.id for lc in cfg.lanes}
    removed = sorted(c for c, x in have.items() if c not in wanted and x.deleted_at is None)
    for c in removed:
        have[c].deleted_at = func.now()
    return Result(code, [lc.id for lc in cfg.lanes], removed)


async def _main(code: str, name: str, cfg: Settings) -> Result:
    engine = create_async_engine(cfg.db.url, poolclass=NullPool)
    try:
        async with async_sessionmaker(engine)() as s, s.begin():
            return await provision(s, code, name, cfg)
    finally:
        await engine.dispose()


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m spbe_edge.provision", description=__doc__)
    p.add_argument("--code", required=True, help="kode SPBE (dari aktivasi)")
    p.add_argument("--name", required=True, help="nama SPBE (dari aktivasi)")
    a = p.parse_args(argv)
    cfg = load_config(os.environ.get("SPBE_CONFIG", "config.yaml"))
    try:
        r = asyncio.run(_main(a.code, a.name, cfg))
    except Refused as e:
        print(e, file=sys.stderr)
        return 2
    print(f"Site {r.site} siap, lajur: {', '.join(r.lanes)}")
    if r.removed:
        print(f"Lajur dinonaktifkan (tidak ada lagi di config): {', '.join(r.removed)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

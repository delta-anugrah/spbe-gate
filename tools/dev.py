"""Run the edge's processing service on this machine without Docker (dev/demo); make dev runs it
next to the web app (make web-dev), which serves the pages.

    make edge-dev                       Postgres + migrate + seed + FastAPI, http://127.0.0.1:8001/api
    edge/.venv/bin/python tools/dev.py --config X   same with another edge config
    edge/.venv/bin/python tools/dev.py stop         stop the local Postgres
    edge/.venv/bin/python tools/dev.py url          prepare Postgres, then print DATABASE_URL

(Windows: edge\\.venv\\Scripts\\python instead of edge/.venv/bin/python.)

Local data lives in .devdata/ (gitignored): pg/ (PostgreSQL via pgserver, keeps running between
runs), face.key (a dev FACE_TEMPLATE_KEY, used unless the variable is already set), serah-token
(the bearer token of the hand-off on 127.0.0.1:8471) and signatures/ (QC).
"""

import argparse
import asyncio
import base64
import os
import subprocess
import sys
from pathlib import Path

import pgserver
from alembic import command
from alembic.config import Config
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from spbe_edge.config import load_config
from spbe_edge.db.models import Site
from spbe_edge.db.seed import load_seed_file
from spbe_edge.db.url import alembic_url, with_database
from spbe_edge.vision.face.crypto import load_face_key

ROOT = Path(__file__).resolve().parents[1]
EDGE = ROOT / "edge"
SEED = EDGE / "tests" / "fixtures" / "seed_basic.yaml"


def face_key(data: Path) -> bytes:
    if os.environ.get("FACE_TEMPLATE_KEY"):
        return load_face_key()
    path = data / "face.key"
    if not path.exists():  # dev only; on a site the key comes from the environment
        path.write_bytes(base64.b64encode(os.urandom(32)))
    return base64.b64decode(path.read_bytes())


def serah_token(data: Path) -> None:
    """Dev token for the hand-off (config.dev.yaml's serah.token_file): 64 hex, owner only."""
    path = data / "serah-token"
    if not path.exists():
        path.write_text(os.urandom(32).hex())
    path.chmod(0o600)


async def prepare(server_url: str, key: bytes) -> str:
    """Create spbe_edge if needed, migrate it, seed it once (crews without dummy faces)."""
    admin = create_async_engine(server_url, isolation_level="AUTOCOMMIT", poolclass=NullPool)
    async with admin.connect() as conn:
        if not await conn.scalar(text("SELECT 1 FROM pg_database WHERE datname = 'spbe_edge'")):
            await conn.execute(text("CREATE DATABASE spbe_edge"))
    await admin.dispose()
    url = with_database(server_url, "spbe_edge")
    alembic_cfg = Config(str(EDGE / "alembic.ini"))
    alembic_cfg.set_main_option("sqlalchemy.url", alembic_url(url))
    await asyncio.to_thread(command.upgrade, alembic_cfg, "head")  # env.py runs its own loop
    engine = create_async_engine(url, poolclass=NullPool)
    async with async_sessionmaker(engine)() as s, s.begin():
        if not await s.scalar(select(func.count()).select_from(Site)):
            await load_seed_file(s, SEED, face_key=key, dummy_faces=False)
    await engine.dispose()
    return url


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("command", nargs="?", choices=["run", "stop", "url"], default="run")
    parser.add_argument("--config", type=Path, default=EDGE / "config.dev.yaml")
    parser.add_argument("--port", type=int, default=8001)  # 8000 is often taken on dev laptops
    parser.add_argument(
        "--data", type=Path, default=ROOT / ".devdata", help="local DB + dev key folder"
    )
    args = parser.parse_args()
    args.data.mkdir(exist_ok=True)
    if args.command == "stop":
        pg = args.data / "pg"
        if not (pg / "postmaster.pid").exists():
            print("Postgres lokal tidak berjalan")
            return 0
        # ponytail: pgserver's public API only stops a server it (re)starts; use its pg_ctl
        from pgserver._commands import POSTGRES_BIN_PATH

        subprocess.run(
            [str(POSTGRES_BIN_PATH / "pg_ctl"), "-D", str(pg), "stop", "-m", "fast", "-w"],
            check=True,
        )
        print("Postgres lokal dihentikan")
        return 0

    server = pgserver.get_server(args.data / "pg", cleanup_mode=None)
    key = face_key(args.data)
    serah_token(args.data)
    url = asyncio.run(
        prepare(str(server.get_uri()).replace("postgresql://", "postgresql+asyncpg://", 1), key)
    )
    if args.command == "url":
        print(url.replace("postgresql+asyncpg://", "postgresql://", 1))  # the web app's pg driver
        return 0
    for lane in load_config(args.config).lanes:  # the dev ANPR camera is a local video, not in git
        if lane.anpr_camera.driver == "file" and not Path(lane.anpr_camera.url).exists():
            print(f"Video ANPR {lane.id} tidak ditemukan: {lane.anpr_camera.url}")
    os.environ.update(
        SPBE_CONFIG=str(args.config),
        SPBE_DB__URL=url,
        FACE_TEMPLATE_KEY=base64.b64encode(key).decode(),
    )
    print(
        f"Proses edge: http://127.0.0.1:{args.port}/api; halaman: make web-dev  (Ctrl+C: berhenti)"
    )
    from spbe_edge.main import serve  # lazy: stop and url must not load the vision stack

    serve(args.port)
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""Migration 0040: a crew goes up with whether this PC has its face, again on every enrolment and
delete, never with a template; every live crew once; downgrade strips the two keys."""

import asyncio
import uuid
from typing import Any

from alembic import command
from alembic.config import Config
from conftest import EDGE, _admin, _server_url
from helpers import valid
from test_migration_0004 import _sql
from test_migration_0028 import COMPANY, CREW

from spbe_edge.db.url import alembic_url, with_database

CREWS = "SELECT payload FROM outbox WHERE kind = 'crews' ORDER BY seq"
TWO_FACES = (
    "INSERT INTO face_templates (id, crew_id, model_name, embedding_enc) "
    "SELECT gen_random_uuid(), id, 'sface', '\\x00'::bytea FROM crews, generate_series(1, 2)"
)


def _crews(url: str) -> list[dict[str, Any]]:
    return [r.payload for r in asyncio.run(_sql(url, CREWS))]


def test_0040_face_status_goes_up() -> None:
    server = _server_url()
    name = f"spbe_mig_{uuid.uuid4().hex[:8]}"
    asyncio.run(_admin(server, f'CREATE DATABASE "{name}"'))
    url = with_database(server, name)
    cfg = Config(str(EDGE / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", alembic_url(url))
    try:
        command.upgrade(cfg, "0039")
        cid = asyncio.run(_sql(url, COMPANY))[0].id
        asyncio.run(_sql(url, CREW, {"c": cid}))
        assert "face_registered" not in _crews(url)[-1]

        command.upgrade(cfg, "0040")  # queues the crew once
        asyncio.run(_sql(url, TWO_FACES))  # one row for the two templates
        asyncio.run(_sql(url, "UPDATE face_templates SET deleted_at = now()"))
        rows = _crews(url)[1:]
        assert [r["face_registered"] for r in rows] == [False, True, False]
        assert sorted(r["face_at"] for r in rows) == [r["face_at"] for r in rows]
        for r in rows:
            valid("awak", r)  # the contract's keys and no others: nothing of the face itself

        command.downgrade(cfg, "0039")
        assert all({"face_registered", "face_at"}.isdisjoint(r) for r in _crews(url))
        asyncio.run(_sql(url, TWO_FACES))
        assert len(_crews(url)) == 4  # the triggers are gone
    finally:
        asyncio.run(_admin(server, f'DROP DATABASE "{name}" WITH (FORCE)'))

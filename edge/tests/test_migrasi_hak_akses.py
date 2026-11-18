"""Migration 0005 (hak akses): roles + role_permissions seeded like today's behaviour,
users.role becomes a FK, a leftover ADMIN/HQ/REGION user stops the upgrade, and a downgrade
restores the CHECK."""

import asyncio
import uuid
from typing import Any

import pytest
from alembic import command
from alembic.config import Config
from conftest import EDGE, _admin, _server_url
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from spbe_edge.db.url import alembic_url, with_database

FEATURES = (
    "gate gate-langsung proses logbook skid-tank truk-agen uji-wajah daftar-wajah plat "
    "perusahaan kendaraan dokumen petugas hak-akses peran aktivasi-pc"
).split()
DEVELOPER_ONLY = {"hak-akses", "peran", "aktivasi-pc"}
GATE_KEEPER = {
    "gate": "EDIT",
    "gate-langsung": "EDIT",
    "proses": "EDIT",
    "logbook": "VIEW",
    "uji-wajah": "EDIT",
    "plat": "EDIT",
    "kendaraan": "VIEW",
    "perusahaan": "VIEW",
    "dokumen": "VIEW",
}
INSERT_USER = (
    "INSERT INTO users (id, code, name, role, pin_hash) "
    "VALUES (gen_random_uuid(), :c, 'X', :r, 'h')"
)


async def _sql(url: str, sql: str, params: dict[str, Any] | None = None) -> list[Any]:
    engine = create_async_engine(url, poolclass=NullPool)
    async with engine.begin() as conn:
        r = await conn.execute(text(sql), params or {})
        rows = list(r.fetchall()) if r.returns_rows else []
    await engine.dispose()
    return rows


def _q(url: str, sql: str, params: dict[str, Any] | None = None) -> list[Any]:
    return asyncio.run(_sql(url, sql, params))


def _perms(url: str, role: str) -> dict[str, str]:
    rows = _q(url, "SELECT feature, level FROM role_permissions WHERE role = :r", {"r": role})
    return {r.feature: r.level for r in rows}


@pytest.fixture
def fresh() -> Any:
    server = _server_url()
    name = f"spbe_mig_{uuid.uuid4().hex[:8]}"
    asyncio.run(_admin(server, f'CREATE DATABASE "{name}"'))
    url = with_database(server, name)
    cfg = Config(str(EDGE / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", alembic_url(url))
    try:
        yield url, cfg
    finally:
        asyncio.run(_admin(server, f'DROP DATABASE "{name}" WITH (FORCE)'))


def test_hak_akses_awal(fresh: Any) -> None:
    url, cfg = fresh
    command.upgrade(cfg, "0005")

    roles = _q(url, "SELECT code, name, built_in, code_prefix FROM roles ORDER BY code")
    assert [tuple(r) for r in roles] == [
        ("DEVELOPER", "Developer", True, "DEV"),
        ("GATE_KEEPER", "Petugas Gate", True, "GK"),
        ("SITE_SUPERVISOR", "Supervisor", True, "SPV"),
    ]
    assert _perms(url, "DEVELOPER") == {}
    assert _perms(url, "SITE_SUPERVISOR") == {
        f: "EDIT" for f in FEATURES if f not in DEVELOPER_ONLY
    }
    assert _perms(url, "GATE_KEEPER") == GATE_KEEPER

    _q(url, INSERT_USER, {"c": "OK-1", "r": "GATE_KEEPER"})
    with pytest.raises(DBAPIError):
        _q(url, INSERT_USER, {"c": "BAD-1", "r": "ADMIN"})

    command.downgrade(cfg, "0004")
    tables = _q(url, "SELECT to_regclass('roles') AS r, to_regclass('audit_akses') AS a")[0]
    assert tables.r is None and tables.a is None
    _q(url, INSERT_USER, {"c": "OLD-OK", "r": "ADMIN"})  # the old CHECK allows it again
    with pytest.raises(DBAPIError):
        _q(url, INSERT_USER, {"c": "BAD-2", "r": "NOPE"})
    _q(url, INSERT_USER, {"c": "OK-2", "r": "SITE_SUPERVISOR"})


def test_user_lama_menghentikan_upgrade(fresh: Any) -> None:
    url, cfg = fresh
    command.upgrade(cfg, "0004")
    _q(url, INSERT_USER, {"c": "OLD-1", "r": "HQ"})

    with pytest.raises(Exception, match="HQ"):
        command.upgrade(cfg, "0005")

    assert _q(url, "SELECT role FROM users WHERE code = 'OLD-1'")[0].role == "HQ"
    assert _q(url, "SELECT to_regclass('roles') AS r")[0].r is None  # nothing half-applied

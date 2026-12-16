"""Migration 0013: document origin, number key, doc_check on, role actions, outbox snapshots."""

import asyncio
import uuid
from typing import Any

import pytest
from alembic import command
from alembic.config import Config
from conftest import EDGE, _admin, _server_url
from sqlalchemy.exc import DBAPIError
from test_migration_0004 import _sql

from spbe_edge.db.url import alembic_url, with_database

DOC = (
    "INSERT INTO documents (id, type, number, site_id, company_id, qty, uom, product, "
    "valid_from, valid_to{cols}) SELECT gen_random_uuid(), :t, :n, s.id, c.id, 10, 'CYL', "
    "'LPG_3KG', now(), now() + interval '1 day'{vals} FROM sites s, companies c LIMIT 1"
)
NEW = DOC.format(cols=", source, reason", vals=", :src, :why")
OLD = DOC.format(cols="", vals="")
SETTING = "SELECT enabled, updated_by FROM gate_settings WHERE key = 'doc_check'"
EDIT_1 = "0193f000-0000-7000-8000-000000000001"  # document_edits ids: canonical lowercase
EDIT_2 = "0193f000-0000-7000-8000-000000000002"


def _db() -> tuple[str, str, str, Config]:
    server = _server_url()
    name = f"spbe_mig_{uuid.uuid4().hex[:8]}"
    asyncio.run(_admin(server, f'CREATE DATABASE "{name}"'))
    url = with_database(server, name)
    cfg = Config(str(EDGE / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", alembic_url(url))
    return server, name, url, cfg


def _doc(url: str, number: str, src: str = "CLOUD", why: str | None = None, **kw: Any) -> None:
    p = {"t": "LO", "n": number, "src": src, "why": why}
    asyncio.run(_sql(url, NEW, p))
    if kw:
        sets = ", ".join(f"{k} = :{k}" for k in kw)
        asyncio.run(
            _sql(url, f"UPDATE documents SET {sets} WHERE number = :n", {"n": number, **kw})
        )


def test_0013_documents() -> None:
    server, name, url, cfg = _db()
    try:
        command.upgrade(cfg, "0012")
        asyncio.run(
            _sql(
                url,
                "INSERT INTO sites (id, code, name, timezone) "
                "VALUES (gen_random_uuid(), 'S', 'S', 'Asia/Jakarta')",
            )
        )
        asyncio.run(
            _sql(
                url,
                "INSERT INTO companies (id, code, name, kind) "
                "VALUES (gen_random_uuid(), 'C', 'C', 'AGENT')",
            )
        )
        asyncio.run(_sql(url, OLD, {"t": "LO", "n": " lo/1"}))
        asyncio.run(_sql(url, OLD, {"t": "SPA", "n": "SPA/1"}))
        command.upgrade(cfg, "0013")

        rows = asyncio.run(
            _sql(
                url,
                "SELECT source, reason, number_key, cloud_checked, conflict "
                "FROM documents ORDER BY number",
            )
        )
        assert {r.source for r in rows} == {"GATE"}
        assert {r.reason for r in rows} == {"Data sebelum SPA/LO cloud"}
        assert sorted(r.number_key for r in rows) == ["LO:LO/1", "SPA:SPA/1"]
        assert not any(r.cloud_checked or r.conflict for r in rows)

        with pytest.raises(DBAPIError):  # GATE needs a reason of 10 characters
            _doc(url, "LO/2", "GATE", "pendek")
        with pytest.raises(DBAPIError):
            _doc(url, "LO/2", "GATE", None)
        _doc(url, "LO/2", "GATE", "Dokumen fisik dari agen")
        with pytest.raises(DBAPIError):  # same key as ' lo/1'
            _doc(url, "LO/1", "CLOUD")

        _doc(url, "LO/3", "CLOUD")
        asyncio.run(_sql(url, "UPDATE documents SET conflict = true WHERE number = ' lo/1'"))
        _doc(url, "LO/1", "CLOUD")  # the old one is a conflict: both may live
        with pytest.raises(DBAPIError):
            _doc(url, "lo/3", "CLOUD")
        asyncio.run(_sql(url, "UPDATE documents SET status = 'CANCELLED' WHERE number = 'LO/3'"))
        _doc(url, "lo/3", "CLOUD")  # a cancelled one frees the number
        key = asyncio.run(_sql(url, "SELECT number_key FROM documents WHERE number = 'lo/3'"))
        assert key[0].number_key == "LO:LO/3"

        # the trigger follows an edit of the number
        asyncio.run(_sql(url, "UPDATE documents SET number = ' lo   9 ' WHERE number = 'LO/2'"))
        key = asyncio.run(_sql(url, "SELECT number_key FROM documents WHERE number = ' lo   9 '"))
        assert key[0].number_key == "LO:LO 9"

        command.downgrade(cfg, "0012")
        cols = asyncio.run(
            _sql(
                url,
                "SELECT 1 FROM information_schema.columns "
                "WHERE table_name = 'documents' AND column_name = 'number_key'",
            )
        )
        assert cols == []
        asyncio.run(_sql(url, "UPDATE documents SET status = 'CANCELLED' WHERE number = ' lo/1'"))
        with pytest.raises(DBAPIError):  # UNIQUE(type, number) is back
            asyncio.run(_sql(url, OLD, {"t": "SPA", "n": "SPA/1"}))
    finally:
        asyncio.run(_admin(server, f'DROP DATABASE "{name}" WITH (FORCE)'))


def test_0013_doc_check_on_unless_saved() -> None:
    server, name, url, cfg = _db()
    try:
        command.upgrade(cfg, "0012")
        command.upgrade(cfg, "0013")
        assert asyncio.run(_sql(url, SETTING))[0].enabled is True
        command.downgrade(cfg, "0012")
        asyncio.run(_sql(url, "DELETE FROM gate_settings WHERE key = 'doc_check'"))
        off = "INSERT INTO gate_settings (key, enabled, updated_by) VALUES ('doc_check', false, :b)"
        asyncio.run(_sql(url, off, {"b": str(uuid.uuid4())}))
        command.upgrade(cfg, "0013")
        assert asyncio.run(_sql(url, SETTING))[0].enabled is False  # a saved choice stays
    finally:
        asyncio.run(_admin(server, f'DROP DATABASE "{name}" WITH (FORCE)'))


ACTIONS_Q = "SELECT role, action FROM role_actions WHERE feature = 'dokumen'"
LEVEL_Q = "SELECT role, level FROM role_permissions WHERE feature = 'dokumen'"
ALL3 = ("batal", "buat_manual", "ubah")


def test_0013_role_actions_and_sync_state() -> None:
    server, name, url, cfg = _db()
    try:
        command.upgrade(cfg, "0012")
        asyncio.run(_sql(url, "DELETE FROM role_permissions WHERE feature = 'dokumen'"))
        command.upgrade(cfg, "0013")
        got = {(r.role, r.action) for r in asyncio.run(_sql(url, ACTIONS_Q))}
        assert got == {("GATE_KEEPER", "buat_manual")} | {("SITE_SUPERVISOR", a) for a in ALL3}
        levels = {(r.role, r.level) for r in asyncio.run(_sql(url, LEVEL_Q))}
        assert levels == {("GATE_KEEPER", "VIEW"), ("SITE_SUPERVISOR", "VIEW")}
        keys = asyncio.run(_sql(url, "SELECT key FROM sync_state ORDER BY key"))
        assert [r.key for r in keys] == ["docs_cursor", "docs_pulled_at", "grants_0013"]
        command.downgrade(cfg, "0012")
        assert asyncio.run(_sql(url, LEVEL_Q)) == []  # the VIEWs 0013 gave go again
        assert asyncio.run(_sql(url, "SELECT key FROM sync_state")) == []
    finally:
        asyncio.run(_admin(server, f'DROP DATABASE "{name}" WITH (FORCE)'))


def test_0013_keeps_a_developers_grants() -> None:
    """A level a Developer set stays (EDIT gives all three actions), and outlives a downgrade."""
    server, name, url, cfg = _db()
    try:
        command.upgrade(cfg, "0012")
        asyncio.run(
            _sql(url, "UPDATE role_permissions SET level = 'EDIT' WHERE feature = 'dokumen'")
        )
        asyncio.run(
            _sql(
                url,
                "INSERT INTO role_permissions (role, feature, level) "
                "VALUES ('GATE_KEEPER', 'dokumen', 'EDIT') ON CONFLICT DO NOTHING",
            )
        )
        command.upgrade(cfg, "0013")
        got = {(r.role, r.action) for r in asyncio.run(_sql(url, ACTIONS_Q))}
        assert got == {(r, a) for r in ("GATE_KEEPER", "SITE_SUPERVISOR") for a in ALL3}
        command.downgrade(cfg, "0012")
        levels = {(r.role, r.level) for r in asyncio.run(_sql(url, LEVEL_Q))}
        assert levels == {("GATE_KEEPER", "EDIT"), ("SITE_SUPERVISOR", "EDIT")}
    finally:
        asyncio.run(_admin(server, f'DROP DATABASE "{name}" WITH (FORCE)'))


def test_0013_cleans_staff_names() -> None:
    """Names reach the cloud (created_by_name, edited_by_name): the characters it refuses go."""
    server, name, url, cfg = _db()
    try:
        command.upgrade(cfg, "0012")
        add = (
            "INSERT INTO users (id, code, name, role, pin_hash) "
            "VALUES (gen_random_uuid(), :c, :n, 'GATE_KEEPER', 'x')"
        )
        names = {
            "GK-901": ("Budi <Santoso>", "Budi Santoso"),
            "GK-902": ("<>\t", "GK-902"),  # nothing left: its code
            "GK-903": ("Ujang Ma'ruf & Co", "Ujang Ma'ruf & Co"),  # the cloud takes ' and &
            "GK-904": (f"Budi{chr(0x2028)}X", "BudiX"),
            "GK-905": (f"Ani\x85 {chr(0x2029)}Wati", "Ani Wati"),
        }
        for code, (raw, _) in names.items():
            asyncio.run(_sql(url, add, {"c": code, "n": raw}))
        command.upgrade(cfg, "0013")
        rows = asyncio.run(_sql(url, "SELECT code, name FROM users WHERE code LIKE 'GK-90%'"))
        assert {r.code: r.name for r in rows} == {code: want for code, (_, want) in names.items()}
    finally:
        asyncio.run(_admin(server, f'DROP DATABASE "{name}" WITH (FORCE)'))


def test_outbox_snapshot_per_update() -> None:
    """Two offline edits reach the cloud as two versions: the payload is fixed when queued."""
    server, name, url, cfg = _db()
    try:
        command.upgrade(cfg, "0013")
        asyncio.run(
            _sql(
                url,
                "INSERT INTO sites (id, code, name, timezone) "
                "VALUES (gen_random_uuid(), 'S', 'S', 'Asia/Jakarta')",
            )
        )
        asyncio.run(
            _sql(
                url,
                "INSERT INTO companies (id, code, name, kind) "
                "VALUES (gen_random_uuid(), 'C', 'C', 'AGENT')",
            )
        )
        _doc(url, "LO/1", "GATE", "Dokumen fisik dari agen")
        asyncio.run(
            _sql(
                url,
                "UPDATE documents SET qty = 11, edited_by_name = 'Budi', "
                "edit_reason = 'Salah ketik jumlah', edited_at = '2026-12-16T03:04:05Z', "
                f"edited_id = '{EDIT_1}' WHERE number = 'LO/1'",
            )
        )
        edit_2 = f"UPDATE documents SET qty = 12, edited_id = '{EDIT_2}' WHERE number = 'LO/1'"
        asyncio.run(_sql(url, edit_2))
        # the barrier's status change is no new edit: its payload must not resend EDIT_2
        asyncio.run(_sql(url, "UPDATE documents SET status = 'IN_USE' WHERE number = 'LO/1'"))
        q = "SELECT payload FROM outbox WHERE kind = 'documents' ORDER BY seq"
        p = [r.payload for r in asyncio.run(_sql(url, q))]
        assert [x["qty"] for x in p] == ["10.000", "11.000", "12.000", "12.000"]
        assert [x.get("edit_id") for x in p] == [None, EDIT_1, EDIT_2, None]
        assert p[3]["status"] == "IN_USE"
        assert p[0]["source"] == "GATE" and p[0]["cloud_checked"] is False
        assert "edited_by_name" not in p[0] and "created_by_name" not in p[1]  # null is left out
        assert p[1]["edited_by_name"] == "Budi" and p[1]["edit_reason"] == "Salah ketik jumlah"
        assert p[1]["edited_at"].startswith("2026-12-16T03:04:05") and "edited_by" not in p[1]
        assert p[0]["reason"] == "Dokumen fisik dari agen"
    finally:
        asyncio.run(_admin(server, f'DROP DATABASE "{name}" WITH (FORCE)'))


def test_0013_legacy_clashes_become_conflicts() -> None:
    """Legacy rows sharing a key: the oldest stays, the newer become conflicts, upgrade passes."""
    server, name, url, cfg = _db()
    try:
        command.upgrade(cfg, "0012")
        for tbl, vals in (
            ("sites (id, code, name, timezone)", "gen_random_uuid(), 'S', 'S', 'Asia/Jakarta'"),
            ("companies (id, code, name, kind)", "gen_random_uuid(), 'C', 'C', 'AGENT'"),
        ):
            asyncio.run(_sql(url, f"INSERT INTO {tbl} VALUES ({vals})"))
        for n in ("LO/1", " lo/1", "lo/1  ", "LO/2"):
            asyncio.run(_sql(url, OLD, {"t": "LO", "n": n}))
            asyncio.run(_sql(url, "SELECT pg_sleep(0.01)"))  # distinct created_at
        asyncio.run(_sql(url, OLD, {"t": "LO", "n": "\tLO/9\n"}))
        asyncio.run(_sql(url, OLD, {"t": "LO", "n": "LO/9"}))  # legal: the raw strings differ
        asyncio.run(_sql(url, "UPDATE documents SET status = 'CANCELLED' WHERE number = 'LO/9'"))
        command.upgrade(cfg, "0013")
        q = "SELECT number, conflict, number_key FROM documents ORDER BY created_at, id"
        rows = asyncio.run(_sql(url, q))
        assert [(r.number, r.conflict) for r in rows][:4] == [
            ("LO/1", False),
            (" lo/1", True),
            ("lo/1  ", True),
            ("LO/2", False),
        ]
        assert {r.number_key for r in rows[4:]} == {"LO:LO/9"}  # tab and newline trimmed
        assert [r.conflict for r in rows[4:]] == [False, False]  # the cancelled one is no clash
    finally:
        asyncio.run(_admin(server, f'DROP DATABASE "{name}" WITH (FORCE)'))

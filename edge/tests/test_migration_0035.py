"""Migration 0035: driver electron_tcp and its settings on rfid_readers, defaults for a saved row,
their bounds; downgrade drops them."""

import asyncio

import pytest
from alembic import command
from conftest import _admin
from sqlalchemy.exc import DBAPIError
from test_migration_0004 import _sql
from test_migration_0013 import _db

SETTINGS = "power_dbm, beep, freq_min_ch, freq_max_ch, scan_time, strength_window_s"
NEW = (
    "INSERT INTO rfid_readers (id, code, name, driver, host, port) "
    "VALUES (gen_random_uuid(), :code, 'Gate', :driver, '10.43.0.50', 6000)"
)
BAD = (
    "power_dbm = 31",
    "freq_min_ch = 12",
    "freq_min_ch = 5, freq_max_ch = 4",
    "scan_time = 2",
    "strength_window_s = 0.4",
)


def test_0035_rfid_electron() -> None:
    server, name, url, cfg = _db()
    try:
        command.upgrade(cfg, "0034")
        asyncio.run(_sql(url, NEW, {"code": "RFID-001", "driver": "uhf_tcp"}))
        with pytest.raises(DBAPIError):
            asyncio.run(_sql(url, NEW, {"code": "RFID-002", "driver": "electron_tcp"}))
        command.upgrade(cfg, "0035")
        asyncio.run(_sql(url, NEW, {"code": "RFID-002", "driver": "electron_tcp"}))

        row = asyncio.run(_sql(url, f"SELECT {SETTINGS} FROM rfid_readers WHERE code = 'RFID-001'"))
        assert tuple(row[0]) == (30, True, 0, 11, 3, 2.0)
        for bad in BAD:
            with pytest.raises(DBAPIError):
                asyncio.run(_sql(url, f"UPDATE rfid_readers SET {bad}"))

        asyncio.run(_sql(url, "DELETE FROM rfid_readers WHERE driver = 'electron_tcp'"))
        command.downgrade(cfg, "0034")
        cols = asyncio.run(
            _sql(
                url,
                "SELECT 1 FROM information_schema.columns "
                "WHERE table_name = 'rfid_readers' AND column_name = 'power_dbm'",
            )
        )
        assert cols == [] and len(asyncio.run(_sql(url, "SELECT * FROM rfid_readers"))) == 1
    finally:
        asyncio.run(_admin(server, f'DROP DATABASE "{name}" WITH (FORCE)'))

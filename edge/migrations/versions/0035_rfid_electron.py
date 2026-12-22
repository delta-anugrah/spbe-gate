"""rfid_readers: driver electron_tcp and its settings (power, beep, frequency, scan time, strength)

Revision ID: 0035
Revises: 0034
Create Date: 2026-12-22 23:30:00

The Electron HW-VX6346KL replaces the GRIT readers (T-104). It sends no RSSI, so the edge measures
a tag's strength as the share of its polls in the last strength_window_s that saw it. The columns
are the reader's settings the Reader RFID page sets: power_dbm 0..30 (30 by default) and beep (on
by default), both the owner's choice 2026-12-22 (legal check of the power: OQ #29), the Indonesia
band's channels freq_min_ch..freq_max_ch (920.125 + N x 0.25 MHz, N 0..11) and scan_time (x100 ms,
3..255). Existing rows keep their driver and get the defaults. Not a contract table: no outbox
trigger. Downgrade fails while an electron_tcp row exists (the old driver CHECK), else drops them.
"""

from collections.abc import Sequence
from typing import Any

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0035"
down_revision: str | Sequence[str] | None = "0034"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

T = "rfid_readers"
COLUMNS: tuple[tuple[str, sa.types.TypeEngine[Any], str, str | None], ...] = (
    ("power_dbm", sa.SmallInteger(), "30", "power_dbm BETWEEN 0 AND 30"),
    ("beep", sa.Boolean(), "true", None),
    ("freq_min_ch", sa.SmallInteger(), "0", "freq_min_ch BETWEEN 0 AND 11"),
    ("freq_max_ch", sa.SmallInteger(), "11", "freq_max_ch BETWEEN 0 AND 11"),
    ("scan_time", sa.SmallInteger(), "3", "scan_time BETWEEN 3 AND 255"),
    ("strength_window_s", sa.REAL(), "2.0", "strength_window_s BETWEEN 0.5 AND 10"),
)


def _driver(*values: str) -> None:
    op.drop_constraint(op.f("ck_rfid_readers_driver"), T, type_="check")
    listed = ", ".join(f"'{v}'" for v in values)
    op.create_check_constraint(op.f("ck_rfid_readers_driver"), T, f"driver IN ({listed})")


def upgrade() -> None:
    _driver("uhf_tcp", "electron_tcp", "sim")
    for name, type_, default, check in COLUMNS:
        op.add_column(T, sa.Column(name, type_, server_default=sa.text(default), nullable=False))
        if check is not None:
            op.create_check_constraint(op.f(f"ck_rfid_readers_{name}"), T, check)
    op.create_check_constraint(op.f("ck_rfid_readers_freq_range"), T, "freq_min_ch <= freq_max_ch")


def downgrade() -> None:
    op.drop_constraint(op.f("ck_rfid_readers_freq_range"), T, type_="check")
    for name, _type, _default, _check in COLUMNS:
        op.drop_column(T, name)  # drops its CHECK with it
    _driver("uhf_tcp", "sim")

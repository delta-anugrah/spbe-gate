"""The bon: 80 mm lines and their ESC/POS bytes; the print door with and without a printer."""

from datetime import UTC, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from spbe_edge.devices.printer import NoPrinter, SimPrinter, UsbLpPrinter
from spbe_edge.receipt import CUT, INIT, WIDTH, Bon, escpos, lines

JKT = ZoneInfo("Asia/Jakarta")
BON = Bon(
    spbe="SPBE Chunur",
    plate="D 8123 ABC",
    company="PT Agen Sejahtera Bersama Sentosa Makmur Jaya Abadi Selamanya",
    document="LO LO-2026-000456",
    gate_in_at=datetime(2026, 12, 17, 1, 5, tzinfo=UTC),
    gate_out_at=None,
    gi_number="GI-2026-000123",
    cylinders=560,
)


def test_the_bon_fits_80_mm_and_shows_times_in_site_time() -> None:
    text = lines(BON, JKT)
    assert all(len(line) <= WIDTH for line in text)
    assert "Jam masuk  : 17-12-2026 08:05 WIB" in text
    assert "Jam keluar : -" in text and "No. GI     : GI-2026-000123" in text
    assert "Tabung     : 560" in text
    assert sum(line.startswith("Perusahaan") for line in text) == 1 and len(text) > 11  # wrapped


def test_escpos_starts_clean_and_ends_with_a_cut() -> None:
    data = escpos(lines(BON, JKT))
    assert data.startswith(INIT) and data.endswith(CUT) and b"BON KELUAR" in data


def test_no_printer_plugged_in_is_said_plainly(tmp_path: Path) -> None:
    missing = UsbLpPrinter(str(tmp_path / "lp*"))
    try:
        missing.write(b"x")
        raise AssertionError("wrote without a printer")
    except NoPrinter:
        pass
    port = tmp_path / "lp0"
    port.write_bytes(b"")
    UsbLpPrinter(str(tmp_path / "lp*")).write(b"bon")
    assert port.read_bytes() == b"bon"


def test_the_sim_printer_keeps_what_it_got() -> None:
    sim = SimPrinter()
    sim.write(b"a")
    assert sim.sent == [b"a"]

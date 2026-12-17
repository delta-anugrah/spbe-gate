"""The bon (receipt) of a visit, 80 mm thermal paper (48 characters of Font A): one list of lines
for both the tablet's preview and the ESC/POS bytes, so what is shown is what prints."""

import unicodedata
from dataclasses import dataclass
from datetime import datetime
from zoneinfo import ZoneInfo

WIDTH = 48  # Font A on 80 mm paper
ESC, GS = b"\x1b", b"\x1d"
INIT = ESC + b"@"
CENTER, LEFT = ESC + b"a\x01", ESC + b"a\x00"
BOLD_ON, BOLD_OFF = ESC + b"E\x01", ESC + b"E\x00"
CUT = b"\n\n\n" + GS + b"V\x42\x00"  # feed, then a partial cut
EMPTY = "-"


@dataclass(frozen=True)
class Bon:
    spbe: str
    plate: str
    company: str | None
    document: str | None  # "LO LO-2026-000456"
    gate_in_at: datetime
    gate_out_at: datetime | None
    gi_number: str | None
    cylinders: int | None


def _ascii(text: str) -> str:
    """What a printer's code page surely has: accents dropped, anything else a '?'."""
    folded = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return "".join(c if " " <= c <= "~" else "?" for c in folded)


def _when(at: datetime | None, tz: ZoneInfo) -> str:
    return at.astimezone(tz).strftime("%d-%m-%Y %H:%M %Z") if at else EMPTY


def _pair(label: str, value: str) -> list[str]:
    """`Label    : value`, the value wrapped under itself when long."""
    head = f"{label:<11}: "
    room = WIDTH - len(head)
    value = _ascii(value) or EMPTY
    parts = [value[i : i + room] for i in range(0, len(value), room)]
    return [head + parts[0], *(" " * len(head) + p for p in parts[1:])]


def lines(bon: Bon, tz: ZoneInfo) -> list[str]:
    """The bon's text, line by line, at most WIDTH characters each."""
    out = [_ascii(bon.spbe)[:WIDTH].center(WIDTH), "BON KELUAR".center(WIDTH), "-" * WIDTH]
    out += _pair("Plat", bon.plate)
    out += _pair("Perusahaan", bon.company or EMPTY)
    out += _pair("Dokumen", bon.document or EMPTY)
    out += _pair("Jam masuk", _when(bon.gate_in_at, tz))
    out += _pair("Jam keluar", _when(bon.gate_out_at, tz))
    out += _pair("No. GI", bon.gi_number or "menunggu (manual)")
    if bon.cylinders is not None:
        out += _pair("Tabung", f"{bon.cylinders:,}".replace(",", "."))
    return [*out, "-" * WIDTH]


def escpos(text: list[str]) -> bytes:
    """ESC/POS for the lines: the two title lines centred and bold, then a cut."""
    title, body = text[:2], text[2:]
    head = CENTER + BOLD_ON + "\n".join(t.strip() for t in title).encode() + b"\n" + BOLD_OFF
    return INIT + head + LEFT + "\n".join(body).encode("ascii", "replace") + CUT

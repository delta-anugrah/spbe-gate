"""Indonesian plate normalization (SPEC-EDGE §5): OCR text -> 'B 9123 KXA' (display) / 'B9123KXA'.

A plate (TNKB) is region code + number + series: ^([A-Z]{1,2})(\\d{1,4})([A-Z]{0,3})$, where the
region is an official code (REGION_CODES) and the number 1-9999 without a leading 0. Position-based
correction: inside the number O->0 I->1 L->1 B->8 S->5 Z->2 G->6, among the letters the reverse. Of
all ways to split the text the one needing the fewest corrections wins. The number must keep at
least one real digit, so a word such as 'SOLAR' does not turn into a plate. A region read only as
digits ('8' for B) counts only when the OCR set it apart ('8 9123 KXA'): in '8635UH' the region
letter was missed and the 8 starts the number of 'N 8635 UH'."""

import re
from dataclasses import dataclass
from itertools import product

TO_DIGIT = str.maketrans("OILBSZG", "0118526")
TO_LETTER = str.maketrans("018526", "OIBSZG")

# Korlantas region codes (Perpol 7/2021 + 2024 Papua); PG unconfirmed: OPEN_QUESTIONS #10
REGION_CODES = frozenset(
    # Sumatra
    "BL BB BK BA BM BP BH BD BG BN BE "
    # Java
    "A B D E F T Z G H K R AA AB AD L W N P S M AE AG "
    # Bali, Nusa Tenggara
    "DK DR EA DH EB ED "
    # Kalimantan
    "KB DA KH KT KU "
    # Sulawesi
    "DB DL DM DN DT DD DP DW DC "
    # Maluku, Papua
    "DE DG PA PB PY PS PT PG".split()
)


@dataclass(frozen=True)
class Plate:
    region: str
    number: str
    suffix: str

    @property
    def display(self) -> str:
        return " ".join(part for part in (self.region, self.number, self.suffix) if part)

    @property
    def key(self) -> str:
        return self.region + self.number + self.suffix


def normalize(raw: str) -> Plate | None:
    groups = re.findall(r"[A-Z0-9]+", raw.upper())  # the OCR's runs of characters between gaps
    text = "".join(groups)
    best: tuple[int, Plate] | None = None
    for p in (1, 2):
        for d in (1, 2, 3, 4):
            if not 0 <= len(text) - p - d <= 3:
                continue
            region, number, suffix = text[:p], text[p : p + d], text[p + d :]
            r, n = region.translate(TO_LETTER), number.translate(TO_DIGIT)
            s = suffix.translate(TO_LETTER)
            if not (r in REGION_CODES and n.isdigit() and n[0] != "0" and (s.isalpha() or not s)):
                continue
            if not any(c.isdigit() for c in number):
                continue
            if region.isdigit() and len(groups[0]) != p:
                continue
            cost = _changed(region, r) + _changed(number, n) + _changed(suffix, s)
            if best is None or cost < best[0]:
                best = (cost, Plate(r, n, s))
    return best[1] if best else None


def lookalike_keys(plate: Plate) -> set[str]:
    """The other plates the OCR can take this one for: in the narrow plate lettering a W in the
    series reads as an H, 7 of 9 sharp stills on pc-spbe-01 (2026-12-24)."""
    letters = ["HW" if c in "HW" else c for c in plate.suffix]
    return {plate.region + plate.number + "".join(s) for s in product(*letters)} - {plate.key}


def _changed(before: str, after: str) -> int:
    return sum(a != b for a, b in zip(before, after, strict=True))

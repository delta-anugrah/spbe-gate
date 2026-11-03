import pytest

from spbe_edge.vision.anpr.plate_rules import normalize


@pytest.mark.parametrize(
    ("raw", "display"),
    [
        # every shape the format allows, with OCR noise around it
        ("B 9123 KXA", "B 9123 KXA"),
        ("B9123KXA", "B 9123 KXA"),
        ("b 9123 kxa", "B 9123 KXA"),
        ("B-9123-KXA", "B 9123 KXA"),
        ("B.9123.KXA", "B 9123 KXA"),
        ("  B 9123 KXA \n", "B 9123 KXA"),
        ("B91 23K XA", "B 9123 KXA"),
        ("B 1", "B 1"),
        ("B 1 A", "B 1 A"),
        ("B 12 XY", "B 12 XY"),
        ("AB 1234 CD", "AB 1234 CD"),
        ("DK 1234 ABC", "DK 1234 ABC"),
        ("BB 1 BB", "BB 1 BB"),
        ("D 8123 ABC", "D 8123 ABC"),
        # letters misread inside the number: O->0 I->1 L->1 B->8 S->5 Z->2 G->6
        ("B 9O23 KXA", "B 9023 KXA"),
        ("B 9I23 KXA", "B 9123 KXA"),
        ("B 9l23 KXA", "B 9123 KXA"),
        ("B 9B23 KXA", "B 9823 KXA"),
        ("B 9S23 KXA", "B 9523 KXA"),
        ("B 9Z23 KXA", "B 9223 KXA"),
        ("B 9G23 KXA", "B 9623 KXA"),
        # digits misread among the letters: the reverse mapping
        ("8 9123 KXA", "B 9123 KXA"),
        ("B 9123 KX0", "B 9123 KXO"),
        ("B 9123 K5A", "B 9123 KSA"),
        ("B 9123 1XA", "B 9123 IXA"),
        ("D 2345 Z6", "D 2345 ZG"),
        ("BL 8L23 ABC", "BL 8123 ABC"),
        ("8K 1234 XY", "BK 1234 XY"),
        # the split that needs the fewest corrections wins
        ("AB12", "AB 12"),
        # region codes from across the country (Korlantas list, incl. the 2024 Papua codes)
        ("BL 1234 AB", "BL 1234 AB"),
        ("KT 8123 XY", "KT 8123 XY"),
        ("DW 1 A", "DW 1 A"),
        ("EB 77 C", "EB 77 C"),
        ("PY 1234 AB", "PY 1234 AB"),
    ],
)
def test_normalizes_ocr_text(raw: str, display: str) -> None:
    plate = normalize(raw)

    assert plate is not None and plate.display == display


@pytest.mark.parametrize(
    "raw",
    [
        "",
        "   ",
        "B",
        "BKXA",  # no number
        "ABCDEFG",
        "SOLAR",  # only plate-shaped after correcting every 'digit': no real digit in the number
        "B 9123 KXAB",  # 4-letter suffix
        "B 12345 ABCD",  # too long
        # no such region code: C I J O Q U V X Y are never a region on their own
        "135",  # a side-panel number OCR'd as 'I 35'
        "C 1234 AB",
        "DI 1234 AB",
        "XA 12 AB",
        # the number never starts with 0
        "B 0123 XY",
        "B 01",
        "BO 1234",  # 'BO' is no region and 'B 0123' starts with 0
        # a region read only as digits ('8' for B) counts when the OCR set it apart ('8 9123 KXA');
        # otherwise its letter was missed and the 8 starts the number: 'N 8635 UH' read '8635UH'
        "8635UH",
        "8635-UH",
        " 8764BI",
        "672",
        "89123 KXA",
    ],
)
def test_rejects_text_that_is_not_a_plate(raw: str) -> None:
    assert normalize(raw) is None


def test_key_is_the_display_without_spaces() -> None:
    plate = normalize("b 9123 kxa")

    assert plate is not None and plate.key == "B9123KXA"

"""Free text typed into a form: the bpt cloud refuses `<` and `>` for good (teks-tidak-aman), and
the web forms refuse all six characters, so the edge does the same before a row is written."""

TIDAK_AMAN = frozenset("<>\"'&`")


def aman(s: str) -> bool:
    return TIDAK_AMAN.isdisjoint(s)

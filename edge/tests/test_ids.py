import time
import uuid

from spbe_edge.ids import uuid7


def test_uuid7_has_version_7_and_rfc_variant() -> None:
    u = uuid7()

    assert u.version == 7
    assert u.variant == uuid.RFC_4122


def test_uuid7_embeds_unix_ms_so_ids_sort_by_creation_time() -> None:
    before = time.time_ns() // 1_000_000
    first = uuid7()
    time.sleep(0.002)
    second = uuid7()
    after = time.time_ns() // 1_000_000

    assert before <= first.int >> 80 <= after
    assert first < second

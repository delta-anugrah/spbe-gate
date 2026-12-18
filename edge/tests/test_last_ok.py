from spbe_edge.api.app import last_seen_ok

T1, T2 = "2026-12-18T03:00:00+00:00", "2026-12-18T03:00:10+00:00"


def test_a_device_up_is_stamped_and_a_device_down_keeps_its_last_stamp() -> None:
    store: dict[str, str] = {}

    first = last_seen_ok(store, "rfid", {"RFID-001": True, "RFID-002": False}, T1)
    second = last_seen_ok(store, "rfid", {"RFID-001": False, "RFID-002": True}, T2)

    assert first == {"RFID-001": T1, "RFID-002": None}  # never seen up
    assert second == {"RFID-001": T1, "RFID-002": T2}


def test_kinds_do_not_share_a_code() -> None:
    store: dict[str, str] = {}
    last_seen_ok(store, "io", {"A": True}, T1)

    assert last_seen_ok(store, "anpr", {"A": False}, T2) == {"A": None}

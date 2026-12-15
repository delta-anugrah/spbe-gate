"""Device passwords at rest (ADR 0004): their own key, derived from the face key; row bound."""

import uuid

import pytest
from cryptography.exceptions import InvalidTag

from spbe_edge.devices.secrets import device_key, open_secret, seal_secret

ROOT = bytes(range(32))


def test_a_sealed_password_opens_with_its_row_and_key_only() -> None:
    key, row = device_key(ROOT), uuid.uuid4()

    blob = seal_secret("rahasia@123", key, row)

    assert open_secret(blob, key, row) == "rahasia@123"
    assert b"rahasia" not in blob
    with pytest.raises(InvalidTag):
        open_secret(blob, key, uuid.uuid4())  # copied onto another camera
    with pytest.raises(InvalidTag):
        open_secret(blob, ROOT, row)  # the face key itself does not open it


def test_the_device_key_is_its_own_and_always_the_same() -> None:
    assert device_key(ROOT) == device_key(ROOT)
    assert device_key(ROOT) != ROOT and len(device_key(ROOT)) == 32

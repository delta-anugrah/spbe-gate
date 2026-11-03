import base64
import uuid

import pytest
from cryptography.exceptions import InvalidTag

from spbe_edge.vision.face.crypto import decrypt_template, encrypt_template, load_face_key

KEY = bytes(range(32))
CREW = uuid.UUID("00000000-0000-7000-8000-000000000001")
EMBEDDING = bytes(range(256)) * 2  # 512 bytes = 128 float32, the SFace size


def test_roundtrip_returns_original_bytes() -> None:
    blob = encrypt_template(EMBEDDING, KEY, CREW)

    assert decrypt_template(blob, KEY, CREW) == EMBEDDING


def test_blob_is_nonce_ciphertext_tag_without_plaintext() -> None:
    blob = encrypt_template(EMBEDDING, KEY, CREW)

    assert len(blob) == 12 + len(EMBEDDING) + 16
    assert EMBEDDING[:32] not in blob


def test_same_embedding_encrypts_differently_each_time() -> None:
    assert encrypt_template(EMBEDDING, KEY, CREW) != encrypt_template(EMBEDDING, KEY, CREW)


def test_decrypt_rejects_wrong_key() -> None:
    with pytest.raises(InvalidTag):
        decrypt_template(encrypt_template(EMBEDDING, KEY, CREW), bytes(32), CREW)


def test_template_copied_onto_another_crew_does_not_decrypt() -> None:
    with pytest.raises(InvalidTag):
        decrypt_template(encrypt_template(EMBEDDING, KEY, CREW), KEY, uuid.UUID(int=CREW.int + 1))


def test_decrypt_rejects_tampered_ciphertext() -> None:
    blob = encrypt_template(EMBEDDING, KEY, CREW)
    tampered = blob[:20] + bytes([blob[20] ^ 1]) + blob[21:]

    with pytest.raises(InvalidTag):
        decrypt_template(tampered, KEY, CREW)


def test_load_face_key_decodes_32_byte_base64(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FACE_TEMPLATE_KEY", base64.b64encode(KEY).decode())

    assert load_face_key() == KEY


@pytest.mark.parametrize(
    "value",
    [None, base64.b64encode(bytes(16)).decode(), "not base64!"],
    ids=["missing", "16-bytes", "garbage"],
)
def test_load_face_key_rejects_missing_or_bad_key(
    monkeypatch: pytest.MonkeyPatch, value: str | None
) -> None:
    if value is None:
        monkeypatch.delenv("FACE_TEMPLATE_KEY", raising=False)
    else:
        monkeypatch.setenv("FACE_TEMPLATE_KEY", value)

    with pytest.raises(ValueError, match="FACE_TEMPLATE_KEY"):
        load_face_key()

"""Device passwords at rest, the plate cameras' RTSP passwords (ADR 0004): AES-256-GCM with a key
derived from FACE_TEMPLATE_KEY by HKDF, so one root secret serves both and neither key opens the
other's data. blob = nonce || ciphertext || tag; the row id is bound, so a blob copied onto another
camera does not open."""

import os
import uuid

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

NONCE_BYTES = 12
INFO = b"spbe-gate device secrets v1"


def device_key(root: bytes) -> bytes:
    return HKDF(algorithm=hashes.SHA256(), length=32, salt=None, info=INFO).derive(root)


def seal_secret(text: str, key: bytes, row_id: uuid.UUID) -> bytes:
    nonce = os.urandom(NONCE_BYTES)
    return nonce + AESGCM(key).encrypt(nonce, text.encode(), row_id.bytes)


def open_secret(blob: bytes, key: bytes, row_id: uuid.UUID) -> str:
    plain = AESGCM(key).decrypt(blob[:NONCE_BYTES], blob[NONCE_BYTES:], row_id.bytes)
    return plain.decode()

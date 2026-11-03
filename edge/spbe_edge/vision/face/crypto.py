"""Face templates at rest (CLAUDE.md hard rule 2): AES-256-GCM, blob = nonce || ciphertext || tag.

The crew id is bound as associated data, so a template copied onto another crew won't decrypt."""

import base64
import binascii
import os
import uuid

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

NONCE_BYTES = 12


def load_face_key() -> bytes:
    raw = os.environ.get("FACE_TEMPLATE_KEY")
    if not raw:
        raise ValueError("FACE_TEMPLATE_KEY is not set (base64 of 32 random bytes)")
    try:
        key = base64.b64decode(raw, validate=True)
    except binascii.Error as e:
        raise ValueError("FACE_TEMPLATE_KEY is not valid base64") from e
    if len(key) != 32:
        raise ValueError(f"FACE_TEMPLATE_KEY must decode to 32 bytes, got {len(key)}")
    return key


def encrypt_template(embedding: bytes, key: bytes, crew_id: uuid.UUID) -> bytes:
    nonce = os.urandom(NONCE_BYTES)
    return nonce + AESGCM(key).encrypt(nonce, embedding, crew_id.bytes)


def decrypt_template(blob: bytes, key: bytes, crew_id: uuid.UUID) -> bytes:
    return AESGCM(key).decrypt(blob[:NONCE_BYTES], blob[NONCE_BYTES:], crew_id.bytes)

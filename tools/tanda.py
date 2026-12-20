"""Offline Ed25519 signing of a release manifest (contract kontrak-pembaruan-v1 section 1.1). Run on
Abel's own machine only: the private key is on no server and not in CI.

    uv run --no-project --with cryptography python tools/tanda.py keygen <private key file>
    uv run --no-project --with cryptography python tools/tanda.py sign <manifest.json> <private key file>
    uv run --no-project --with cryptography python tools/tanda.py verify <manifest.json> <public key b64>

keygen asks a password twice, writes the private key as password-encrypted PKCS#8 PEM (mode 0600,
never overwritten) and prints the base64 public key to pin in agen-lokasi and bpt/rilis.py. sign
reads that PEM (asking its password) or a raw 32-byte key, and writes <manifest.json>.sig: the 64 raw
signature bytes in standard base64 (88 characters) plus one newline, over the file's bytes as they are.
Abel's key (2026-12-20): ~/.perta-pas/rilis-ed25519.pem, public wBAolald7op5MMeHl5EmFwvyI3hB+XoEeN17OZ/y47I=.
"""

import base64
import getpass
import os
import sys
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from cryptography.hazmat.primitives.serialization import (
    BestAvailableEncryption,
    Encoding,
    PrivateFormat,
    PublicFormat,
    load_pem_private_key,
)


def keygen(path: Path) -> str:
    sandi = getpass.getpass("Sandi kunci: ").encode()
    if not sandi or sandi != getpass.getpass("Ulangi sandi: ").encode():
        raise SystemExit("sandi kosong atau tidak sama")
    key = Ed25519PrivateKey.generate()
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)  # an old key is never replaced
    with os.fdopen(fd, "wb") as f:
        f.write(key.private_bytes(Encoding.PEM, PrivateFormat.PKCS8, BestAvailableEncryption(sandi)))
    return base64.b64encode(key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)).decode()


def _private(path: Path) -> Ed25519PrivateKey:
    if path.stat().st_mode & 0o077:
        raise SystemExit(f"{path} is readable by others: chmod 600 it first")
    raw = path.read_bytes()
    if raw.startswith(b"-----BEGIN"):
        try:
            key = load_pem_private_key(raw, getpass.getpass("Sandi kunci: ").encode() or None)
        except (ValueError, TypeError):
            raise SystemExit("sandi salah atau berkas kunci rusak") from None
        if not isinstance(key, Ed25519PrivateKey):
            raise SystemExit(f"{path} is not an Ed25519 key")
        return key
    if len(raw) != 32:
        raise SystemExit(f"{path} is not a raw 32-byte Ed25519 key or a PEM key")
    return Ed25519PrivateKey.from_private_bytes(raw)


def sign(manifest: Path, key: Path) -> Path:
    signature = _private(key).sign(manifest.read_bytes())
    out = manifest.with_name(manifest.name + ".sig")
    out.write_bytes(base64.b64encode(signature) + b"\n")
    return out


def verify(manifest: Path, public_b64: str) -> bool:
    sig = manifest.with_name(manifest.name + ".sig").read_bytes()
    if len(sig) != 89 or not sig.endswith(b"\n"):
        return False
    public = Ed25519PublicKey.from_public_bytes(base64.b64decode(public_b64, validate=True))
    try:
        public.verify(base64.b64decode(sig[:-1], validate=True), manifest.read_bytes())
    except InvalidSignature:
        return False
    return True


def main(argv: list[str]) -> int:
    match argv:
        case ["keygen", path]:
            print(keygen(Path(path)))
        case ["sign", manifest, key]:
            print(sign(Path(manifest), Path(key)))
        case ["verify", manifest, public]:
            ok = verify(Path(manifest), public)
            print("tanda tangan OK" if ok else "tanda tangan SALAH", file=sys.stdout if ok else sys.stderr)
            return 0 if ok else 1
        case _:
            print(__doc__, file=sys.stderr)
            return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

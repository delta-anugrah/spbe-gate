"""The release manifest (contract kontrak-pembaruan-v1 section 1): `buat` writes it for a bundle,
`periksa` checks one against its bundle. Standard library only (CI and `deploy/pc-spbe/bundle.sh`).

    python3 tools/manifest.py buat <bundle.tar.gz> <versi> <commit> <cabang> <db_head|-> <agen> > manifest.json
    python3 tools/manifest.py periksa <manifest.json> <bundle.tar.gz>
    python3 tools/manifest.py db-head <edge/migrations/versions>
"""

import hashlib
import json
import re
import sys
from datetime import UTC, datetime
from pathlib import Path

CABANG_RILIS = "dev"  # releases are tagged on dev (additions 2026-12-20 A)
VERSI = re.compile(r"(0|[1-9]\d{0,2})\.(0|[1-9]\d{0,2})\.(0|[1-9]\d{0,2})")
RULES: dict[str, re.Pattern[str]] = {
    "versi": VERSI,
    "agen": VERSI,
    "commit": re.compile(r"[0-9a-f]{40}"),
    "berkas": re.compile(r"[a-z0-9.-]{1,80}\.tar\.gz"),
    "sha256": re.compile(r"[0-9a-f]{64}"),
    "db_head": re.compile(r"[A-Za-z0-9_]{1,64}"),
    "dibuat": re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ"),
}
KEYS = {"agen", "berkas", "cabang", "commit", "db_head", "dibuat", "format", "jenis", "produk"}
KEYS |= {"sha256", "ukuran", "versi"}
MAX_SIZE = 1_073_741_824
_REVISION = re.compile(r'^revision(?::[^=]*)?=\s*"([^"]+)"', re.M)
_DOWN = re.compile(r'^down_revision(?::[^=]*)?=\s*(.+)$', re.M)


def dump(m: dict[str, object]) -> bytes:
    """The exact bytes signed: keys sorted, compact, UTF-8, no trailing newline."""
    return json.dumps(m, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def db_head(versions: Path) -> str:
    """The one alembic revision no other names as its down_revision."""
    revs, downs = set(), set()
    for f in versions.glob("*.py"):
        text = f.read_text(encoding="utf-8")
        if found := _REVISION.search(text):
            revs.add(found.group(1))
        if found := _DOWN.search(text):
            downs.update(re.findall(r'"([^"]+)"', found.group(1)))
    heads = revs - downs
    if len(heads) != 1:
        raise SystemExit(f"expected one alembic head, found {sorted(heads)}")
    return heads.pop()


def check(m: object, bundle: Path | None = None) -> list[str]:
    """What breaks section 1's rules (an empty list: none); with the bundle, its size and sha256 too."""
    if not isinstance(m, dict):
        return ["not an object"]
    bad = [f"keys {sorted(set(m) ^ KEYS)}"] if set(m) != KEYS else []
    for key, rule in RULES.items():
        v = m.get(key)
        if key == "db_head" and v is None:
            continue
        if not isinstance(v, str) or not rule.fullmatch(v):
            bad.append(f"{key} {v!r}")
    if m.get("format") != 1 or m.get("cabang") != CABANG_RILIS:
        bad.append(f"format {m.get('format')!r} / cabang {m.get('cabang')!r}")
    if (m.get("produk"), m.get("jenis")) != ("spbe-gate", "SPBE"):
        bad.append(f"produk {m.get('produk')!r} / jenis {m.get('jenis')!r}")
    size = m.get("ukuran")
    if not isinstance(size, int) or isinstance(size, bool) or not 1 <= size <= MAX_SIZE:
        bad.append(f"ukuran {size!r}")
    if bundle is not None:
        if bundle.name != m.get("berkas"):
            bad.append(f"berkas {m.get('berkas')!r} is not {bundle.name}")
        if bundle.stat().st_size != size:
            bad.append(f"ukuran {size!r} is not {bundle.stat().st_size}")
        if sha256(bundle) != m.get("sha256"):
            bad.append("sha256 does not match the bundle")
    return bad


def build(bundle: Path, versi: str, commit: str, cabang: str, head: str, agen: str) -> bytes:
    m: dict[str, object] = {
        "agen": agen,
        "berkas": bundle.name,
        "cabang": cabang,
        "commit": commit,
        "db_head": None if head == "-" else head,
        "dibuat": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "format": 1,
        "jenis": "SPBE",
        "produk": "spbe-gate",
        "sha256": sha256(bundle),
        "ukuran": bundle.stat().st_size,
        "versi": versi,
    }
    if bad := check(m, bundle):
        raise SystemExit("manifest refused: " + "; ".join(bad))
    return dump(m)


def verify(manifest: Path, bundle: Path) -> list[str]:
    raw = manifest.read_bytes()
    try:
        m = json.loads(raw)
    except ValueError:
        return ["not JSON"]
    bad = check(m, bundle)
    if raw != dump(m):
        bad.append("not in the signed form (sorted keys, compact, no trailing newline)")
    return bad


def main(argv: list[str]) -> int:
    match argv:
        case ["buat", bundle, versi, commit, cabang, head, agen]:
            sys.stdout.buffer.write(build(Path(bundle), versi, commit, cabang, head, agen))
        case ["periksa", manifest, bundle]:
            if bad := verify(Path(manifest), Path(bundle)):
                print("manifest SALAH: " + "; ".join(bad), file=sys.stderr)
                return 1
            print("manifest OK")
        case ["db-head", versions]:
            print(db_head(Path(versions)))
        case _:
            print(__doc__, file=sys.stderr)
            return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

"""DEV/TEST stand-in for agen-lokasi: serah /ambil -> bpt.spbe.kirim -> serah /tandai.

Standard library only. Not for sites: the site agent adds backoff, quarantine and its certificate
handling. Never prints a token or a payload."""

import argparse
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from pathlib import Path
from typing import Any

# The serah kind is the edge table name; the contract names the same records by jenis.
JENIS = {
    "visits": "visit",
    "transactions": "transaksi",
    "overrides": "override",
    "unloading_params": "bongkar",
    "qc_samplings": "qc",
    "vehicles": "kendaraan",
    "companies": "perusahaan",
    "documents": "dokumen",
    "crews": "awak",
}
TEMPORARY = frozenset({"tunda", "batas-harian", "bentrok", "waktu-depan"})


class SenderError(Exception):
    pass


def _call(
    url: str, headers: dict[str, str], body: dict[str, Any] | None = None
) -> dict[str, Any]:
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(url, data=data, headers=headers)
    if data is not None:
        req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=30) as r:  # noqa: S310 (operator-given http(s) URL)
            return json.loads(r.read())  # type: ignore[no-any-return]
    except urllib.error.HTTPError as e:
        raise SenderError(f"{urllib.parse.urlsplit(url).path} answered {e.code}") from None
    except (urllib.error.URLError, OSError, ValueError) as e:
        raise SenderError(f"{urllib.parse.urlsplit(url).path} failed: {type(e).__name__}") from None


def satu_putaran(
    serah: str,
    serah_token: str,
    bpt: str,
    token: str,
    *,
    host: str | None = None,
    gerbang: str | None = None,
    sertifikat: str | None = None,
    alasan: Counter[str] | None = None,
) -> dict[str, int]:
    """One round; counts per answer (`lewati` = unknown kind, not sent). A temporary code
    raises SenderError after the rows that did go through are acknowledged."""
    auth = {"Authorization": f"Bearer {serah_token}"}
    baris = _call(f"{serah}/serah/v1/ambil?batas=500", auth)["baris"]
    counts: Counter[str] = Counter()
    items = []
    for b in baris:
        if b["kind"] in JENIS:
            items.append(
                {
                    "event_id": b["event_id"],
                    "seq": b["seq"],
                    "jenis": JENIS[b["kind"]],
                    "data": b["payload"],
                }
            )
        else:
            counts["lewati"] += 1
    if not items:
        return dict(counts)
    headers = {"Authorization": f"token {token}"}
    if host:
        headers["Host"] = host
    if gerbang:
        headers["X-BPT-Gerbang-Mesin"] = gerbang
    if sertifikat:
        headers["X-BPT-Sertifikat"] = urllib.parse.quote(sertifikat, safe="")
    answer = _call(
        f"{bpt}/api/method/bpt.spbe.kirim", headers, {"versi": 1, "kejadian": items}
    )
    acked, wait = [], None
    for h in answer["message"]["hasil"]:
        if h["hasil"] == "tolak" and h.get("alasan") in TEMPORARY:
            wait = wait or h["alasan"]
            continue
        counts[h["hasil"]] += 1
        if h["hasil"] == "tolak" and alasan is not None:
            alasan[h.get("alasan", "?")] += 1
        if h["hasil"] in ("baru", "sudah"):
            acked.append(h["event_id"])
    if acked:
        _call(f"{serah}/serah/v1/tandai", auth, {"event_ids": acked})
    if wait:
        raise SenderError(f"temporary code {wait}: try again later")
    return dict(counts)


def _read(path: str | None) -> str | None:
    return Path(path).read_text().strip() if path else None


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--serah", default="http://127.0.0.1:8471")
    p.add_argument("--serah-token-file", required=True)
    p.add_argument("--bpt", required=True)
    p.add_argument("--token-file", required=True, help="file holding key:secret")
    p.add_argument("--host")
    p.add_argument("--gerbang-file")
    p.add_argument("--sertifikat-file")
    p.add_argument("--sekali", action="store_true", help="drain once and exit")
    a = p.parse_args(argv)
    serah_token, token = _read(a.serah_token_file), _read(a.token_file)
    sertifikat = Path(a.sertifikat_file).read_text() if a.sertifikat_file else None
    total: Counter[str] = Counter()
    reasons: Counter[str] = Counter()
    try:
        while True:
            assert serah_token and token
            n = satu_putaran(
                a.serah,
                serah_token,
                a.bpt,
                token,
                host=a.host,
                gerbang=_read(a.gerbang_file),
                sertifikat=sertifikat,
                alasan=reasons,
            )
            total.update(n)
            if not n.get("baru", 0) + n.get("sudah", 0):  # nothing acknowledged: drained or stuck
                if a.sekali:
                    break
                time.sleep(5)
    except SenderError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        pass
    extra = " ".join(f"{k}={v}" for k, v in sorted(reasons.items()))
    print(f"baru={total['baru']} sudah={total['sudah']} tolak={total['tolak']} {extra}".strip())
    return 0


if __name__ == "__main__":
    sys.exit(main())

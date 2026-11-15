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


class Ringkasan:
    """What a run counted so far. A refused or skipped row stays unsent, so every round fetches it
    again: `dihitung` makes tolak, lewati and the reasons count once per event."""

    def __init__(self) -> None:
        self.total: Counter[str] = Counter()
        self.alasan: Counter[str] = Counter()
        self.dihitung: set[str] = set()

    def hitung(self, round_: Counter[str], key: str, event_id: str, why: str | None = None) -> None:
        if key in ("tolak", "lewati"):
            if event_id in self.dihitung:
                return
            self.dihitung.add(event_id)
        round_[key] += 1
        self.total[key] += 1
        if key == "tolak":
            self.alasan[why or "?"] += 1

    def baris(self) -> str:
        extra = " ".join(f"{k}={v}" for k, v in sorted(self.alasan.items()))
        t = self.total
        line = f"baru={t['baru']} sudah={t['sudah']} tolak={t['tolak']}"
        if t["lewati"]:
            line += f" lewati={t['lewati']}"
        return f"{line} {extra}".strip()


def satu_putaran(
    serah: str,
    serah_token: str,
    bpt: str,
    token: str,
    *,
    host: str | None = None,
    gerbang: str | None = None,
    sertifikat: str | None = None,
    ringkasan: Ringkasan | None = None,
) -> dict[str, int]:
    """One round; new counts per answer (`lewati` = unknown kind, not sent). A temporary code
    raises SenderError after the rows that did go through are acknowledged."""
    ringkasan = ringkasan or Ringkasan()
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
            ringkasan.hitung(counts, "lewati", b["event_id"])
    if not items:
        return dict(counts)
    headers = {"Authorization": f"token {token}"}
    if host:
        headers["Host"] = host
    if gerbang:
        headers["X-BPT-Gerbang-Mesin"] = gerbang
    if sertifikat:
        # a PEM, or bpt's siapkan_uji `.sertifikat` file, which is already escaped; a PEM has no %
        pem = urllib.parse.unquote(sertifikat)
        headers["X-BPT-Sertifikat"] = urllib.parse.quote(pem, safe="")
    answer = _call(
        f"{bpt}/api/method/bpt.spbe.kirim", headers, {"versi": 1, "kejadian": items}
    )
    acked, wait = [], None
    for h in answer["message"]["hasil"]:
        if h["hasil"] == "tolak" and h.get("alasan") in TEMPORARY:
            wait = wait or h["alasan"]
            continue
        ringkasan.hitung(counts, h["hasil"], h["event_id"], h.get("alasan"))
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
    ringkasan = Ringkasan()
    status = 0
    try:
        serah_token, token = _read(a.serah_token_file), _read(a.token_file)
        if not serah_token or not token:
            raise SenderError("file token kosong")
        sertifikat = Path(a.sertifikat_file).read_text() if a.sertifikat_file else None
        while True:
            n = satu_putaran(
                a.serah,
                serah_token,
                a.bpt,
                token,
                host=a.host,
                gerbang=_read(a.gerbang_file),
                sertifikat=sertifikat,
                ringkasan=ringkasan,
            )
            if not n.get("baru", 0) + n.get("sudah", 0):  # nothing acknowledged: drained or stuck
                if a.sekali:
                    break
                time.sleep(5)
    except SenderError as e:
        print(f"error: {e}", file=sys.stderr)
        status = 1
    except KeyboardInterrupt:
        pass
    print(ringkasan.baris())  # also after an error: what went through before it
    return status


if __name__ == "__main__":
    sys.exit(main())

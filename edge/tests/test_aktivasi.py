"""deploy/pc-spbe/aktivasi.sh: asks again after an empty or refused code or no connection (T-55)."""

import shutil
import subprocess
from pathlib import Path

import pytest
from conftest import EDGE

AKTIVASI = EDGE.parent / "deploy" / "pc-spbe" / "aktivasi.sh"
BASH = shutil.which("bash")
pytestmark = pytest.mark.skipif(BASH is None, reason="needs bash")

# the texts agen-lokasi prints for each outcome
HASIL = {
    "ok": ("Aktivasi berhasil. Perangkat PC-1 (SPBE).", "", 0),
    "kosong": ("", "Kode aktivasi kosong atau terlalu panjang.", 1),
    "salah": (
        "",
        "Kode aktivasi tidak sah atau sudah tidak berlaku. Minta kode baru dari kantor.",
        1,
    ),
    "putus": (
        "",
        "Tidak dapat terhubung ke server (timed out). Bila server sempat memproses, kode terpakai.",
        1,
    ),
    "terpakai": ("", "Kode sudah terpakai. Minta kantor mencabut PC ini dan membuat kode baru.", 1),
}
AGEN = """#!/usr/bin/env bash
n=$(($(cat "$1/n" 2>/dev/null || echo 0) + 1))
echo "$n" > "$1/n"
read -r out err rc < <(sed -n "${n}p" "$1/hasil")
cat "$1/$out"; cat "$1/$err" >&2
exit "$rc"
"""


def _jalan(
    tmp_path: Path, urutan: list[str], jawaban: str = ""
) -> tuple[subprocess.CompletedProcess[str], int]:
    for nama, (out, err, _) in HASIL.items():
        (tmp_path / f"{nama}.out").write_text(out + "\n" if out else "")
        (tmp_path / f"{nama}.err").write_text(err + "\n" if err else "")
    (tmp_path / "hasil").write_text("".join(f"{n}.out {n}.err {HASIL[n][2]}\n" for n in urutan))
    agen = tmp_path / "agen.sh"
    agen.write_text(AGEN)
    p = subprocess.run(
        [str(BASH), str(AKTIVASI), str(BASH), str(agen), str(tmp_path)],
        input=jawaban,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    return p, int((tmp_path / "n").read_text())


def test_empty_and_wrong_code_are_asked_again(tmp_path: Path) -> None:
    p, calls = _jalan(tmp_path, ["kosong", "salah", "ok"])
    assert (p.returncode, calls) == (0, 3), p.stderr
    assert "Kode aktivasi belum diketik" in p.stderr
    assert "percobaan 1 dari 5" in p.stderr
    assert "Aktivasi berhasil" in p.stdout


def test_five_refused_codes_stop_with_the_agent_message(tmp_path: Path) -> None:
    p, calls = _jalan(tmp_path, ["salah"] * 6)
    assert (p.returncode, calls) == (1, 5)
    assert p.stderr.strip().endswith("Minta kode baru dari kantor.")
    assert "percobaan 4 dari 5" in p.stderr and "percobaan 5" not in p.stderr


def test_lost_connection_offers_a_retry(tmp_path: Path) -> None:
    p, calls = _jalan(tmp_path, ["putus", "ok"], "\n")
    assert (p.returncode, calls) == (0, 2), p.stderr
    assert "Server tidak dapat dihubungi" in p.stderr


@pytest.mark.parametrize("jawaban", ["n\n", ""])
def test_lost_connection_stops_on_no_or_end_of_input(tmp_path: Path, jawaban: str) -> None:
    p, calls = _jalan(tmp_path, ["putus", "ok"], jawaban)
    assert (p.returncode, calls) == (1, 1)


def test_other_failures_stop_at_once(tmp_path: Path) -> None:
    p, calls = _jalan(tmp_path, ["terpakai", "ok"])
    assert (p.returncode, calls) == (1, 1)
    assert "Kode sudah terpakai" in p.stderr

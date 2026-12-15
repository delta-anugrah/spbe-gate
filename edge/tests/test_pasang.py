"""deploy/pc-spbe/pasang.sh --hanya-config: piped answers make a config the edge loader accepts."""

import shutil
import subprocess
from pathlib import Path

import pytest
from conftest import EDGE

from spbe_edge.config import load_config

PASANG = EDGE.parent / "deploy" / "pc-spbe" / "pasang.sh"
BASH = shutil.which("bash")
pytestmark = pytest.mark.skipif(BASH is None, reason="needs bash")


def _pasang(target: Path, answers: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [str(BASH), str(PASANG), "--hanya-config", str(target)],
        input="\n".join(answers) + "\n",
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )


def test_answers_make_a_valid_config(tmp_path: Path) -> None:
    target = tmp_path / "config.yaml"
    # menus take a choice number; port 9 on loopback is closed, the check fails and 2 keeps it
    answers = [
        *("3", "1"),  # IN and OUT lanes
        # IN-1: a real reader, a sim IO module, an RTSP ANPR camera, webcam 0 for faces
        *("2", "127.0.0.1", "9", "2", ""),
        "1",
        *("2", "rtsp://admin:rahasia@127.0.0.1:9/stream1", "2"),
        *("4", "0"),
        # IN-2: the same reader (offered first, not checked again), next antenna; no cameras
        *("1", ""),
        "1",
        *("1", "2"),
        # IN-3: the same reader and IO module; the tablet camera for faces, the default (Enter)
        *("1", ""),
        "1",
        *("1", ""),
        # OUT-1: a sim reader, the shared sim IO module, webcam 1 for plates
        "2",
        "1",
        *("3", "1"),
    ]
    out = _pasang(target, answers)
    assert out.returncode == 0, out.stdout + out.stderr
    assert "Jalur IN-1 (masuk)" in out.stdout
    assert "rtsp://admin:***@127.0.0.1:9/stream1" in out.stdout
    assert "127.0.0.1:9, antena 2" in out.stdout
    assert "tidak ada (tanpa cek wajah)" in out.stdout
    assert "Kamera wajah  : kamera tablet (kamera depan tablet)" in out.stdout

    cfg = load_config(target)
    lanes = {ln.id: ln for ln in cfg.lanes}
    assert list(lanes) == ["IN-1", "IN-2", "IN-3", "OUT-1"]
    assert (lanes["IN-1"].rfid.reader, lanes["IN-1"].rfid.antenna) == ("rfid-1", 1)
    assert (lanes["IN-2"].rfid.reader, lanes["IN-2"].rfid.antenna) == ("rfid-1", 2)
    assert (lanes["OUT-1"].rfid.reader, lanes["OUT-1"].rfid.antenna) == ("rfid-2", 1)
    assert [ln.io.barrier_coil for ln in cfg.lanes] == [0, 1, 2, 3]
    assert lanes["IN-1"].anpr_camera.driver == "rtsp"
    assert lanes["IN-1"].anpr_camera.url == "rtsp://admin:rahasia@127.0.0.1:9/stream1"
    assert lanes["IN-1"].face_camera is not None and lanes["IN-1"].face_camera.driver == "webcam"
    assert lanes["IN-1"].face_required and not lanes["IN-2"].face_required
    assert lanes["IN-3"].face_camera is not None and lanes["IN-3"].face_camera.driver == "tablet"
    assert lanes["IN-3"].face_required
    assert lanes["IN-2"].anpr_camera.driver == "file"
    assert lanes["OUT-1"].anpr_camera.url == "1" and lanes["OUT-1"].face_camera is None
    readers = {r.id: (r.driver, r.host, r.port) for r in cfg.devices.rfid_readers}
    assert readers == {
        "rfid-1": ("chainway_ur4", "127.0.0.1", 9),
        "rfid-2": ("sim", "127.0.0.1", 1),
    }
    assert [m.driver for m in cfg.devices.io_modules] == ["sim"]
    assert cfg.site.code == load_config(EDGE / "config.example.yaml").site.code  # template kept
    assert "rahasia" not in out.stdout + out.stderr


def test_input_ending_early_writes_nothing(tmp_path: Path) -> None:
    target = tmp_path / "config.yaml"
    out = _pasang(target, ["1", "0"])
    assert out.returncode == 1
    assert "Masukan berakhir" in out.stderr
    assert not target.exists()

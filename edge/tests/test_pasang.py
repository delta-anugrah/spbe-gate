"""deploy/pc-spbe/pasang.sh --hanya-config: piped answers make a config the edge loader accepts."""

import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml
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
    # menus take a choice number; no RFID questions: readers are set on the Reader RFID page
    answers = [
        *("3", "1"),  # IN and OUT lanes
        # IN-1: a sim IO module, an RTSP ANPR camera, webcam 0 for faces
        "1",
        *("2", "rtsp://admin:rahasia@127.0.0.1:9/stream1", "2"),
        *("4", "0"),
        # IN-2: the sim IO module; no cameras
        "1",
        *("1", "2"),
        # IN-3: the sim IO module; the tablet camera for faces, the default (Enter)
        "1",
        *("1", ""),
        # OUT-1: the shared sim IO module, webcam 1 for plates
        "1",
        *("3", "1"),
    ]
    out = _pasang(target, answers)
    assert out.returncode == 0, out.stdout + out.stderr
    assert "Jalur IN-1 (masuk)" in out.stdout
    assert "rtsp://admin:***@127.0.0.1:9/stream1" in out.stdout
    rfid = "RFID          : diatur di web, menu Developer > Perangkat > tab Reader RFID"
    assert rfid in out.stdout
    assert "tidak ada (tanpa cek wajah)" in out.stdout
    assert "Kamera wajah  : kamera tablet (kamera depan tablet)" in out.stdout

    cfg = load_config(target)
    lanes = {ln.id: ln for ln in cfg.lanes}
    assert list(lanes) == ["IN-1", "IN-2", "IN-3", "OUT-1"]
    assert [ln.io.barrier_coils for ln in cfg.lanes] == [[0], [1], [2], [3]]
    assert lanes["IN-1"].anpr_camera.driver == "rtsp"
    assert lanes["IN-1"].anpr_camera.url == "rtsp://admin:rahasia@127.0.0.1:9/stream1"
    assert lanes["IN-1"].face_camera is not None and lanes["IN-1"].face_camera.driver == "webcam"
    assert lanes["IN-1"].face_required and not lanes["IN-2"].face_required
    assert lanes["IN-3"].face_camera is not None and lanes["IN-3"].face_camera.driver == "tablet"
    assert lanes["IN-3"].face_required
    assert lanes["IN-2"].anpr_camera.driver == "file"
    assert lanes["OUT-1"].anpr_camera.url == "1" and lanes["OUT-1"].face_camera is None
    assert [m.driver for m in cfg.devices.io_modules] == ["sim"]
    assert cfg.site.code == load_config(EDGE / "config.example.yaml").site.code  # template kept
    assert "rahasia" not in out.stdout + out.stderr


def test_an_esp32_portal_gets_its_loops_and_one_loop_for_in_and_out(tmp_path: Path) -> None:
    target = tmp_path / "config.yaml"
    answers = [
        *("1", "1"),  # one IN, one OUT lane
        # IN-1: the ESP32, not reachable now (used anyway); loops, relays and loop by default
        *("3", "127.0.0.1", "9", "2", "", "", "", ""),
        *("1", "2"),  # no plate camera, no face camera
        # OUT-1: the same board, its defaults the IN lane's: the one portal
        *("1", "", "", ""),
        "1",
    ]
    out = _pasang(target, answers)
    assert out.returncode == 0, out.stdout + out.stderr

    cfg = load_config(target)
    (board,) = cfg.devices.io_modules
    assert (board.driver, board.loops, board.key_env) == ("esp32_http", 2, "SPBE_RELAY_KEY")
    assert [(ln.io.barrier_coils, ln.io.close_coils, ln.io.loop_input) for ln in cfg.lanes] == [
        ([1], [2], 1),
        ([1], [2], 1),
    ]
    assert "input loop 1" in out.stdout and "Perhatian" not in out.stdout


def test_an_esp32_without_loops_is_named_never_rewritten(tmp_path: Path) -> None:
    data = yaml.safe_load((EDGE / "config.example.yaml").read_text(encoding="utf-8"))
    data["devices"]["io_modules"] = [
        {"id": "relay-wifi", "driver": "esp32_http", "host": "10.42.0.37", "port": 80, "unit": 0}
    ]
    for lane in data["lanes"]:
        lane["io"] = {
            "module": "relay-wifi",
            "barrier_coils": [1],
            "close_coils": [2],
            "loop_input": 1,
        }
    config = tmp_path / "config.yaml"
    config.write_text(yaml.safe_dump(data), encoding="utf-8")
    before = config.read_text(encoding="utf-8")

    out = _ringkas(config)

    assert "tanpa loop (palang turun lewat tombol Selesai di tablet)" in out
    assert "tambahkan 'loops: 2'" in out and "tanpa 'key_env: SPBE_RELAY_KEY'" in out
    assert config.read_text(encoding="utf-8") == before


def test_input_ending_early_writes_nothing(tmp_path: Path) -> None:
    target = tmp_path / "config.yaml"
    out = _pasang(target, ["1", "0"])
    assert out.returncode == 1
    assert "Masukan berakhir" in out.stderr
    assert not target.exists()


def _ringkas(config: Path) -> str:
    """ringkas_config's Python, run on a config written by hand (the installer asks no lowering
    relays: a shared ESP32 portal is typed into config.yaml)."""
    script = PASANG.read_text(encoding="utf-8").split("<<'PY' && return\n", 1)[1].split("\nPY\n")[0]
    out = subprocess.run(
        [sys.executable, "-", str(config), "/nowhere"],
        input=script,
        capture_output=True,
        text=True,
        timeout=60,
        check=True,
    )
    return out.stdout


def test_the_summary_names_the_raise_and_lower_relays(tmp_path: Path) -> None:
    data = yaml.safe_load((EDGE / "config.example.yaml").read_text(encoding="utf-8"))
    data["devices"]["io_modules"] = [
        {
            "id": "relay-wifi",
            "driver": "esp32_http",
            "host": "10.42.0.37",
            "port": 80,
            "unit": 0,
            "loops": 2,
        }
    ]
    data["lanes"][0]["io"] = {
        "module": "relay-wifi",
        "barrier_coils": [1, 3],
        "close_coils": [2, 4],
        "loop_input": 1,
    }
    data["lanes"][1]["io"] = {"module": "relay-wifi", "barrier_coils": [1], "loop_input": 2}
    config = tmp_path / "config.yaml"
    config.write_text(yaml.safe_dump(data), encoding="utf-8")

    out = _ringkas(config)

    assert "10.42.0.37:80 (unit 0), relay naik 1+3, turun 2+4, input loop 1" in out
    assert "10.42.0.37:80 (unit 0), relay 1, input loop 2" in out  # no lowering relay: as before

"""deploy/pc-spbe/cctv-env.sh, which install.sh sources on a first install and on --perbarui-pasang:
edge.env gets the gate photo's SPBE_CCTV__* lines from cctv.sh's files, every other line kept, and
a second run changes nothing (so the update path stays idempotent)."""

import shutil
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).parents[2]
pytestmark = pytest.mark.skipif(shutil.which("bash") is None, reason="needs bash")

# `install` stubbed: the real one sets root ownership, which a test cannot
RUN = """
set -euo pipefail
install() { cp "${@: -2:1}" "${@: -1}"; }
. "$SUMBER/deploy/pc-spbe/cctv-env.sh"
if cctv_env_berubah; then echo changed; else echo same; fi
"""


def run(tmp_path: Path) -> str:
    env = {
        "PATH": "/usr/bin:/bin",
        "SUMBER": str(REPO),
        "ETC": str(tmp_path / "etc"),
        "DATA": "/var/lib/spbe-gate",
        "SEMENTARA": str(tmp_path),
        "CCTV_ETC": str(tmp_path / "cctv"),
    }
    out = subprocess.run(["bash", "-c", RUN], env=env, capture_output=True, text=True, check=True)
    return out.stdout.strip()


def edge_env(tmp_path: Path) -> list[str]:
    return (tmp_path / "etc" / "edge.env").read_text().splitlines()


@pytest.fixture
def pc(tmp_path: Path) -> Path:
    (tmp_path / "etc").mkdir()
    (tmp_path / "etc" / "edge.env").write_text(
        "SPBE_CONFIG=/etc/spbe-gate/config.yaml\nSPBE_CCTV__URL=rtsp://old\nFACE_TEMPLATE_KEY=k\n"
    )
    return tmp_path


def test_without_cctv_only_the_folder_is_set(pc: Path) -> None:
    assert run(pc) == "changed"
    assert edge_env(pc) == [
        "SPBE_CONFIG=/etc/spbe-gate/config.yaml",
        "FACE_TEMPLATE_KEY=k",
        "SPBE_CCTV__FOTO_DIR=/var/lib/spbe-gate/data/foto-gate",
        "SPBE_CCTV__EVENT_DIR=/var/lib/spbe-gate/data/foto-kejadian",
    ]


def test_the_url_is_mediamtxs_kamera_url_and_a_rerun_changes_nothing(pc: Path) -> None:
    (pc / "cctv").mkdir()
    (pc / "cctv" / "setelan").write_text("KAMERA_IP=10.43.0.10\nRELAY_IP=100.64.0.2\nTRANSCODE=1\n")
    (pc / "cctv" / "kamera-kode").write_text("ABCD1234")

    first, second = run(pc), run(pc)

    assert (first, second) == ("changed", "same")
    assert edge_env(pc)[-1] == (
        "SPBE_CCTV__URL=rtsp://admin:ABCD1234@10.43.0.10:554/Streaming/Channels/102"
    )
    assert sum(line.startswith("SPBE_CCTV__") for line in edge_env(pc)) == 3


def test_no_edge_env_is_left_alone(tmp_path: Path) -> None:
    assert run(tmp_path) == "same"
    assert not (tmp_path / "etc" / "edge.env").exists()

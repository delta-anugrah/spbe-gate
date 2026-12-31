"""deploy/pc-spbe/wajah-env.sh, which install.sh sources on an install and on --perbarui-pasang: a
PC keeps its config.yaml across updates, so the old face threshold must be raised in it."""

import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

REPO = Path(__file__).parents[2]
SCRIPT = REPO / "deploy" / "pc-spbe" / "wajah-env.sh"
EXAMPLE = REPO / "edge" / "config.example.yaml"
pytestmark = pytest.mark.skipif(shutil.which("bash") is None, reason="needs bash")


def raised(tmp_path: Path, config: str) -> str:
    """config.yaml after two runs."""
    path = tmp_path / "config.yaml"
    path.write_text(config)
    run = f'set -euo pipefail; . "{SCRIPT}"; ambang_wajah; ambang_wajah'
    env = {"PATH": "/usr/bin:/bin", "ETC": str(tmp_path), "SEMENTARA": str(tmp_path)}
    subprocess.run(["bash", "-c", run], env=env, capture_output=True, text=True, check=True)
    return path.read_text()


def test_the_old_default_becomes_the_new_one_and_nothing_else_changes(tmp_path: Path) -> None:
    new = EXAMPLE.read_text()
    old = new.replace("match_threshold: 0.45", "match_threshold: 0.363")
    assert yaml.safe_load(old)["face"]["match_threshold"] == 0.363

    assert raised(tmp_path, old) == new


@pytest.mark.parametrize("line", ["  match_threshold: 0.5\n", "  match_threshold: 0.3635\n", ""])
def test_a_threshold_set_by_hand_or_none_is_left_alone(tmp_path: Path, line: str) -> None:
    config = f"face:\n{line}  live_threshold: 0.80\n"
    assert raised(tmp_path, config) == config


def test_no_config_yet_is_no_error() -> None:
    run = f'set -euo pipefail; . "{SCRIPT}"; ETC=/nonexistent; ambang_wajah'
    subprocess.run(["bash", "-c", run], env={"PATH": "/usr/bin:/bin"}, check=True)

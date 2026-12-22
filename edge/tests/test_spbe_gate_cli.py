"""deploy/pc-spbe/spbe-gate: the help, and refusals before anything runs (no sudo needed)."""

import shutil
import subprocess
from pathlib import Path

import pytest
from conftest import EDGE

CLI = EDGE.parent / "deploy" / "pc-spbe" / "spbe-gate"
BASH = shutil.which("bash")
pytestmark = pytest.mark.skipif(BASH is None, reason="needs bash")


def _cli(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [str(BASH), str(CLI), *args], capture_output=True, text=True, timeout=10, check=False
    )


def test_no_argument_shows_every_command() -> None:
    out = _cli()
    assert out.returncode == 0
    cmds = "cek status restart log sertifikat ip cari-kamera palang versi update rekaman"
    for cmd in cmds.split():
        assert f"  {cmd}" in out.stdout


@pytest.mark.parametrize(
    ("args", "code"),
    [
        (["apa"], 2),
        (["log", "xyz"], 2),
        (["restart", "xyz"], 2),
        (["palang"], 2),
        (["palang", "IN-1", "atas"], 2),
        (["update"], 2),
        (["update", "/tidak/ada.run"], 1),
        (["rekaman", "hapus"], 2),
    ],
)
def test_refused(args: list[str], code: int) -> None:
    assert _cli(*args).returncode == code


def test_update_refuses_a_quote_in_the_name(tmp_path: Path) -> None:
    berkas = tmp_path / "a'b.run"
    berkas.write_text("")
    assert _cli("update", str(berkas)).returncode == 2

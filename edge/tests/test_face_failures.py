"""The pictures of failed face scans: kept, listed, and gone after a week."""

import time
from pathlib import Path

import numpy as np
import pytest

from spbe_edge import face_failures as ff
from spbe_edge.config import EvidenceConfig

IMG = np.zeros((720, 1280, 3), np.uint8)


async def test_kept_small_and_listed_by_reason(tmp_path: Path) -> None:
    cfg = EvidenceConfig(dir=str(tmp_path))

    await ff.keep_failure(cfg, "gate", "NO_MATCH", IMG, "YAW")
    await ff.keep_failure(cfg, "gate", "NO_FACE", None)  # a camera that sent nothing

    [kept] = ff.failures(cfg)
    assert (kept.scan, kept.reason, kept.hint) == ("gate", "NO_MATCH", "YAW")
    path = ff.failure_path(cfg, kept.id)
    assert path is not None and path.is_file()


async def test_no_folder_or_a_broken_one_does_not_stop_the_scan(tmp_path: Path) -> None:
    (tmp_path / "file").write_text("")
    for folder in (None, str(tmp_path / "file")):
        cfg = EvidenceConfig(dir=folder)
        await ff.keep_failure(cfg, "gate", "NO_MATCH", IMG)
        assert ff.failures(cfg) == []


@pytest.mark.parametrize("name", ["../secret", "..%2fsecret", "x", "1-gate-NO_FACE"])
def test_only_its_own_names_are_opened(tmp_path: Path, name: str) -> None:
    assert ff.failure_path(EvidenceConfig(dir=str(tmp_path)), name) is None


def test_a_picture_goes_after_a_week_or_when_there_are_too_many(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(ff, "MAX_KEPT", 2)
    now = int(time.time())
    for age_s in (0, 60, 120, ff.KEEP_S + 60):
        (tmp_path / f"{(now - age_s) * 1000}-gate-NO_FACE.jpg").touch()

    ff.purge(tmp_path)

    ages = sorted(now - int(p.name.split("-")[0]) // 1000 for p in tmp_path.iterdir())
    assert ages == [0, 60]

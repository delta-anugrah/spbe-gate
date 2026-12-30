"""The pictures of failed face scans: kept, listed, and gone after a week."""

import time
from pathlib import Path
from typing import Any, cast

import httpx
import numpy as np
import pytest

from spbe_edge import face_failures as ff
from spbe_edge.config import EvidenceConfig
from spbe_edge.serah import create_serah_app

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


async def test_handed_to_agen_lokasi_until_acked_and_kept_on_the_pc(tmp_path: Path) -> None:
    token = "ab" * 32
    token_file = tmp_path / "serah-token"
    token_file.write_text(token)
    token_file.chmod(0o600)
    cfg = EvidenceConfig(dir=str(tmp_path))
    await ff.keep_failure(cfg, "gate", "NO_MATCH", IMG, "YAW")
    await ff.keep_failure(cfg, "test", "NO_FACE", IMG)
    app = create_serah_app(cast(Any, None), str(token_file), cfg)  # these routes read no table
    auth = {"Authorization": f"Bearer {token}"}
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://serah/v1/outbox"
    ) as http:
        assert (await http.get("/face-failures")).status_code == 401
        http.headers.update(auth)

        first, second = (await http.get("/face-failures")).json()["scans"]
        assert (first["scan"], first["reason"], first["hint"]) == ("gate", "NO_MATCH", "YAW")
        assert (second["reason"], second["hint"]) == ("NO_FACE", None)
        assert first["at"].endswith("+00:00")

        photo = await http.get(f"/face-failures/{first['id']}")
        assert photo.headers["content-type"] == "image/webp"
        assert photo.content[:4] == b"RIFF" and photo.content[8:12] == b"WEBP"
        assert (await http.get("/face-failures/1-gate-NO_FACE")).status_code == 404

        acks = {"ids": [first["id"], "../../etc/passwd"]}
        assert (await http.post("/face-failure-acks", json=acks)).json() == {"acknowledged": 1}
        assert (await http.get("/face-failures")).json()["scans"] == [second]
    assert len(ff.failures(cfg)) == 2  # the tablet's tab still shows it


def test_a_mark_goes_with_its_picture(tmp_path: Path) -> None:
    now = int(time.time())
    old, new = (f"{(now - age) * 1000}-gate-NO_FACE" for age in (ff.KEEP_S + 60, 0))
    for name in (old, new):
        (tmp_path / f"{name}.jpg").touch()
        (tmp_path / f"{name}.sent").touch()

    ff.purge(tmp_path)

    assert {p.name for p in tmp_path.iterdir()} == {f"{new}.jpg", f"{new}.sent"}

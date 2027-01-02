"""Site PC updates on the edge (design 2026-12-16, additions 2026-12-20 C): the updater's lane hold
(`POST /api/v1/maintenance-hold`, serah-token bearer) and the Developer's "Cek pembaruan"
(`GET /api/v1/updates`, `POST /api/v1/updates/checks`)."""

import json
import os
import time
import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import httpx
import pytest
from helpers import ListSource, Scripted
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from test_api_lanes import CFG, SKID_TAG, SeedClock

from spbe_edge.api import lanes as lanes_api
from spbe_edge.api import pembaruan as pembaruan_api
from spbe_edge.api.app import create_app
from spbe_edge.api.deps import Services
from spbe_edge.bus import Bus
from spbe_edge.config import PembaruanConfig, SerahConfig
from spbe_edge.db import models as m
from spbe_edge.devices.camera import CameraRegistry
from spbe_edge.devices.io import LaneIo
from spbe_edge.devices.io_sim import SimIoModule
from spbe_edge.pemeliharaan import Hold

Sessions = async_sessionmaker[AsyncSession]
TOKEN = "ab" * 32


class ShiftClock(SeedClock):
    """The seed day's clock, moved on by hand to let a hold run out."""

    def __init__(self) -> None:
        super().__init__()
        self.extra = timedelta()

    def now(self) -> datetime:
        return super().now() + self.extra


@dataclass
class Edge:
    http: httpx.AsyncClient
    clock: ShiftClock
    minta: Path
    status: Path
    db: Sessions
    svc: Services

    async def hold(
        self, aktif: bool, token: str = TOKEN, ttl: int = 1200, **more: Any
    ) -> httpx.Response:
        auth = {"Authorization": f"Bearer {token}"}
        body = {"aktif": aktif, "ttl": ttl, **more}
        return await self.http.post("/api/v1/maintenance-hold", json=body, headers=auth)

    async def lane(self, action: str, body: dict[str, Any] | None = None) -> httpx.Response:
        return await self.http.post(f"/api/v1/lanes/IN-1/{action}", json=body or {})


@pytest.fixture
async def edge(db: Sessions, face_key: bytes, tmp_path: Path) -> AsyncIterator[Edge]:
    token = tmp_path / "serah-token"
    token.write_text(TOKEN)
    token.chmod(0o600)
    minta, status = tmp_path / "pembaruan-minta", tmp_path / "pembaruan" / "status.json"
    cfg = CFG.model_copy(
        update={
            "serah": SerahConfig(token_file=str(token)),
            "pembaruan": PembaruanConfig(status_file=str(status), minta_dir=str(minta)),
        }
    )
    clock = ShiftClock()
    svc = Services(
        cfg=cfg,
        sessions=db,
        face=Scripted({}).engine(),
        cameras=CameraRegistry(lambda _cfg: ListSource([])),
        face_key=face_key,
        clock=clock,
    )
    transport = httpx.ASGITransport(app=create_app(svc))
    async with httpx.AsyncClient(transport=transport, base_url="http://edge") as http:
        yield Edge(http, clock, minta, status, db, svc)
    await lanes_api.stop_lanes(svc)


async def staff(db: Sessions, role: str) -> dict[str, str]:
    async with db() as s, s.begin():
        user = m.User(code=f"{role[:3]}-001", name="Marco Abel", role=role, pin_hash="x")
        s.add(user)
        await s.flush()
        return {"x-staff-id": str(user.id)}


# --- the lane hold ------------------------------------------------------------------------------


async def test_no_update_while_palang_darurat_holds_a_barrier(edge: Edge) -> None:
    """A5-F12: the restart would forget the hold, and the next truck's pass lower the barrier."""
    await edge.hold(True)
    io = LaneIo(CFG.lanes[0], SimIoModule(edge.clock), 500, Bus(), edge.clock)
    edge.svc.lane_io["IN-1"] = io
    io.hold()
    held = (await edge.hold(True)).json()["siap"]
    io.end_hold()
    async with io.portal_lock:  # a lowering in progress
        moving = (await edge.hold(True)).json()["siap"]

    assert held is moving is False and (await edge.hold(True)).json()["siap"] is True


async def test_the_hold_needs_the_serah_token(edge: Edge) -> None:
    none = await edge.http.post("/api/v1/maintenance-hold", json={"aktif": True})
    wrong = await edge.hold(True, token="cd" * 32)

    assert none.status_code == wrong.status_code == 401
    assert (await edge.lane("arrive")).status_code == 200  # nothing was held


async def test_an_older_updater_still_finds_its_old_paths(edge: Edge) -> None:
    """agen-lokasi until 1.5.x and an older cek.sh: without them an update would roll back."""
    auth = {"authorization": f"Bearer {TOKEN}"}
    hold = await edge.http.post("/api/pemeliharaan", json={"aktif": True, "ttl": 60}, headers=auth)
    health = await edge.http.get("/api/health")

    assert hold.status_code == 200 and hold.json()["siap"] is True
    assert health.status_code == 200 and health.json()["db"] is True


async def test_a_held_idle_lane_takes_no_new_vehicle_and_the_tablet_sees_it(edge: Edge) -> None:
    on = await edge.hold(True)
    arrive = await edge.lane("arrive")
    tag = await edge.lane("rfid", {"epc": SKID_TAG})
    health = (await edge.http.get("/api/v1/health")).json()

    assert on.status_code == 200
    assert (on.json()["aktif"], on.json()["siap"]) == (True, True)
    assert set(on.json()["lajur"].values()) == {"IDLE"}
    assert (arrive.status_code, arrive.json()["detail"]["reason"]) == (503, "MAINTENANCE")
    assert (tag.status_code, tag.json()["detail"]["reason"]) == (503, "MAINTENANCE")
    assert health["pemeliharaan"] is True
    assert (await edge.http.get("/api/v1/lanes/IN-1")).json()["state"] == "IDLE"


async def test_a_lane_mid_visit_goes_on_and_is_not_ready_until_idle(edge: Edge) -> None:
    assert (await edge.lane("arrive")).status_code == 200  # a truck already on the loop

    busy = (await edge.hold(True)).json()
    tag = await edge.lane("rfid", {"epc": SKID_TAG})  # its own tag, mid-visit
    await edge.lane("reset")
    ready = (await edge.hold(True)).json()  # the updater refreshes it while it waits
    next_truck = await edge.lane("arrive")

    assert (busy["siap"], busy["lajur"]["IN-1"]) == (False, "IDENTIFYING")
    assert tag.status_code == 200
    assert ready["siap"] is True
    assert next_truck.status_code == 503


async def test_update_now_empties_the_lanes_at_once_and_takes_no_truck(edge: Edge) -> None:
    assert (await edge.lane("arrive")).status_code == 200
    released = (await edge.hold(False, ttl=0, kosongkan=True)).json()  # a release empties nothing
    held = (await edge.hold(True, kosongkan=True)).json()

    assert released["lajur"]["IN-1"] == "IDENTIFYING"
    assert held["siap"] is True and set(held["lajur"].values()) == {"IDLE"}
    assert (await edge.lane("arrive")).status_code == 503


async def test_the_hold_ends_by_itself_after_its_ttl_and_on_off(edge: Edge) -> None:
    await edge.hold(True, ttl=60)
    edge.clock.extra = timedelta(seconds=61)  # the updater crashed and never refreshed it
    after_ttl = await edge.lane("arrive")
    await edge.lane("reset")
    await edge.hold(True)
    await edge.hold(False)
    after_off = await edge.lane("arrive")
    health = (await edge.http.get("/api/v1/health")).json()

    assert after_ttl.status_code == after_off.status_code == 200
    assert health["pemeliharaan"] is False


async def test_a_ttl_out_of_range_is_refused(edge: Edge) -> None:
    assert (await edge.hold(True, ttl=0)).status_code == 422
    assert (await edge.hold(True, ttl=7200)).status_code == 422
    assert (await edge.hold(True, ttl=1)).status_code == 200
    off = await edge.hold(False, ttl=0)  # agen-lokasi's release
    assert (off.status_code, off.json()["aktif"], off.json()["siap"]) == (200, False, False)


def test_the_hold_survives_a_restart_and_is_gone_once_off(tmp_path: Path) -> None:
    path, now = tmp_path / "pemeliharaan.json", datetime.fromisoformat("2026-12-20T02:00:00+07:00")
    Hold.load(path).set(True, 1200, now)

    again = Hold.load(path)  # the edge restarted by the swap
    assert again.on(now + timedelta(seconds=1199)) and not again.on(now + timedelta(seconds=1200))
    again.set(False, 0, now)
    assert not path.exists() and not Hold.load(path).on(now)
    path.write_text('{"sampai": "2026-12-20T02:20:00"}')  # no zone: not trusted
    assert Hold.load(path).until is None


# --- the tablet's "Cek pembaruan" ---------------------------------------------------------------


async def test_only_a_signed_in_developer_reads_or_asks(edge: Edge) -> None:
    edge.minta.mkdir()
    keeper = await staff(edge.db, "GATE_KEEPER")

    anon = await edge.http.get("/api/v1/updates")
    read = await edge.http.get("/api/v1/updates", headers=keeper)
    ask = await edge.http.post("/api/v1/updates/checks", headers=keeper)
    stranger = await edge.http.get("/api/v1/updates", headers={"x-staff-id": str(uuid.uuid4())})

    assert anon.status_code == 401
    assert read.status_code == ask.status_code == stranger.status_code == 403
    assert ask.json()["detail"]["reason"] == "DEVELOPER_ONLY"
    assert not (edge.minta / "cek").exists()


async def test_a_pc_without_the_updater_says_so(
    edge: Edge, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    dev = await staff(edge.db, "DEVELOPER")
    (tmp_path / ".versi").write_text("v0.1.6\n")
    monkeypatch.setattr(pembaruan_api, "APP_ROOT", tmp_path)

    status = (await edge.http.get("/api/v1/updates", headers=dev)).json()
    ask = await edge.http.post("/api/v1/updates/checks", headers=dev)
    health = (await edge.http.get("/api/v1/health")).json()

    assert status == {"tersedia": False, "versi_app": "0.1.6", "diminta": None}
    assert (ask.status_code, ask.json()["detail"]["reason"]) == (503, "UPDATER_MISSING")
    assert health["versi"] == "0.1.6"


async def test_the_status_file_is_shown_with_known_keys_only(edge: Edge) -> None:
    dev = await staff(edge.db, "DEVELOPER")
    edge.status.parent.mkdir()
    written = {
        "terpasang": "0.1.6",
        "tujuan": "0.1.7",
        "langkah": "tunggu-lajur",
        "hasil": "berjalan",
        "kode": "",
        "pemicu": "tablet",
        "jeda": False,
        "diperiksa": "2026-12-20T02:00:00+07:00",
        "waktu": "2026-12-20T02:01:00+07:00",
        "pesan": "Menunggu lajur kosong.",
        "rahasia": "never shown",
    }
    edge.status.write_text(json.dumps(written))

    got = (await edge.http.get("/api/v1/updates", headers=dev)).json()

    assert got["tersedia"] is True
    assert (got["terpasang"], got["tujuan"], got["hasil"], got["pemicu"]) == (
        "0.1.6",
        "0.1.7",
        "berjalan",
        "tablet",
    )
    assert "rahasia" not in got
    edge.status.write_text("{not json")
    assert (await edge.http.get("/api/v1/updates", headers=dev)).json()["tersedia"] is False


async def test_a_press_writes_the_request_once_per_two_minutes_and_is_audited(edge: Edge) -> None:
    edge.minta.mkdir()
    dev = await staff(edge.db, "DEVELOPER")

    first = await edge.http.post("/api/v1/updates/checks", headers=dev)
    request = json.loads((edge.minta / "cek").read_text())
    mtime = (edge.minta / "cek").stat().st_mtime
    again = await edge.http.post("/api/v1/updates/checks", headers=dev)
    untouched = (edge.minta / "cek").stat().st_mtime == mtime
    pending = (await edge.http.get("/api/v1/updates", headers=dev)).json()["diminta"]
    old = time.time() - 121
    os.utime(edge.minta / "cek", (old, old))  # the updater never took it
    later = await edge.http.post("/api/v1/updates/checks", headers=dev)

    assert first.json() == {"diminta": True, "sudah": False}
    assert set(request) == {"waktu", "oleh"}
    assert request["oleh"] == "DEV-001"
    assert datetime.fromisoformat(request["waktu"]).tzinfo is not None
    assert again.json() == {"diminta": False, "sudah": True}
    assert untouched
    assert pending is not None
    assert later.json()["diminta"] is True
    assert not (edge.minta / "cek.tmp").exists()
    async with edge.db() as s:
        mine = select(m.AuditAkses).where(m.AuditAkses.action == "PEMBARUAN_CEK")
        audit = (await s.scalars(mine)).all()
    assert [a.detail["hasil"] for a in audit] == ["diminta", "sudah-diminta", "diminta"]
    assert {a.detail["oleh"] for a in audit} == {"DEV-001 Marco Abel"}


async def test_a_folder_the_edge_cannot_write_is_a_clear_refusal(edge: Edge) -> None:
    if os.geteuid() == 0:
        pytest.skip("root writes anywhere")
    edge.minta.mkdir(mode=0o500)
    dev = await staff(edge.db, "DEVELOPER")

    ask = await edge.http.post("/api/v1/updates/checks", headers=dev)

    assert (ask.status_code, ask.json()["detail"]["reason"]) == (503, "UPDATER_NO_ACCESS")
    edge.minta.chmod(0o700)

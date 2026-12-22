"""The plate cameras set on the Kamera ANPR page (ADR 0004): the edge reads anpr_cameras on reload,
opens each lane's CCTV by its RTSP address with the password it sealed, and a lane with none keeps
the config's camera."""

import uuid
from pathlib import Path

from helpers import ListSource
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from spbe_edge.config import CameraConfig, load_config
from spbe_edge.db import models as m
from spbe_edge.devices.anpr_cameras import AnprCameras, rtsp_url
from spbe_edge.devices.camera import CameraRegistry
from spbe_edge.devices.secrets import device_key, seal_secret
from spbe_edge.vision.anpr.area import ReadArea

CFG = load_config(Path(__file__).parents[1] / "config.example.yaml")
LANE_IN, LANE_OUT = CFG.lanes[0], CFG.lanes[1]
Sessions = async_sessionmaker[AsyncSession]


def _registry() -> CameraRegistry:
    return CameraRegistry(lambda _cfg: ListSource([]))  # never a real stream


async def add_camera(db: Sessions, key: bytes, password: str | None = "rahasia@1") -> uuid.UUID:
    """ANPR-001 on IN-1, its password sealed as the edge does."""
    async with db() as s:
        lane = await s.scalar(select(m.Lane.id).where(m.Lane.code == "IN-1"))
        assert lane is not None
        cam = m.AnprCamera(
            id=uuid.uuid4(), code="ANPR-001", name="Plat IN-1", lane_id=lane,
            host="192.168.1.64", port=554, username="admin", channel=101,
        )  # fmt: skip
        if password is not None:
            cam.password_enc = seal_secret(password, device_key(key), cam.id)
        s.add(cam)
        await s.commit()
        return cam.id


def test_the_rtsp_address_quotes_the_login() -> None:
    url = rtsp_url("10.0.0.5", 554, "admin", "p@ss:w/rd", 102, "hikvision")

    assert url == "rtsp://admin:p%40ss%3Aw%2Frd@10.0.0.5:554/Streaming/Channels/102"
    assert rtsp_url("10.0.0.5", 554, "admin", None, 101, "hikvision").startswith(
        "rtsp://admin@10.0.0.5:554/"
    )


def test_a_dahua_stream_is_its_realmonitor_subtype() -> None:
    main = rtsp_url("192.168.1.108", 554, "admin", "pw", 101, "dahua")
    sub = rtsp_url("192.168.1.108", 554, "admin", "pw", 102, "dahua")

    assert main == "rtsp://admin:pw@192.168.1.108:554/cam/realmonitor?channel=1&subtype=0"
    assert sub.endswith("/cam/realmonitor?channel=1&subtype=1")


async def test_a_lane_with_a_camera_uses_it_the_others_keep_the_config(
    db: Sessions, face_key: bytes
) -> None:
    await add_camera(db, face_key)
    cams = AnprCameras(db, face_key, _registry())

    await cams.reload()

    assert cams.for_lane(LANE_IN) == CameraConfig(
        url="rtsp://admin:rahasia%401@192.168.1.64:554/Streaming/Channels/101", driver="rtsp"
    )
    assert cams.for_lane(LANE_OUT) == LANE_OUT.anpr_camera
    [status] = cams.status()
    assert (status.code, status.lane, status.has_password) == ("ANPR-001", "IN-1", True)
    assert cams.stream_urls(102) == {
        "ANPR-001": "rtsp://admin:rahasia%401@192.168.1.64:554/Streaming/Channels/102"
    }  # the recording's stream, whatever channel the plate read uses


async def test_a_dahua_camera_gets_its_brand_s_stream_and_picture(
    db: Sessions, face_key: bytes
) -> None:
    row = await add_camera(db, face_key)
    async with db() as s:
        assert await s.scalar(select(m.AnprCamera.brand)) == "hikvision"  # the column's default
        await s.execute(update(m.AnprCamera).where(m.AnprCamera.id == row).values(brand="dahua"))
        await s.commit()
    cams = AnprCameras(db, face_key, _registry())

    await cams.reload()

    assert cams.for_lane(LANE_IN).url.endswith("/cam/realmonitor?channel=1&subtype=0")
    assert cams.stream_urls(102)["ANPR-001"].endswith("/cam/realmonitor?channel=1&subtype=1")
    snap = cams.snapshot_for(LANE_IN)
    assert snap is not None
    assert snap.url == "http://192.168.1.64:80/cgi-bin/snapshot.cgi?channel=1"


async def test_a_camera_switched_off_for_recording_still_reads_plates(
    db: Sessions, face_key: bytes
) -> None:
    row = await add_camera(db, face_key)
    async with db() as s:
        assert await s.scalar(select(m.AnprCamera.recording)) is True  # the column's default
        await s.execute(update(m.AnprCamera).where(m.AnprCamera.id == row).values(recording=False))
        await s.commit()
    cams = AnprCameras(db, face_key, _registry())

    await cams.reload()

    assert cams.stream_urls(101) == {}
    assert cams.for_lane(LANE_IN).url.startswith("rtsp://admin:rahasia%401@192.168.1.64")


async def test_a_changed_or_removed_camera_closes_the_old_stream(
    db: Sessions, face_key: bytes
) -> None:
    row = await add_camera(db, face_key, password=None)
    registry = _registry()
    cams = AnprCameras(db, face_key, registry)
    await cams.reload()
    first = registry.get(cams.for_lane(LANE_IN))

    async with db() as s:
        await s.execute(update(m.AnprCamera).values(channel=102))
        await s.commit()
    await cams.reload()
    on_102 = cams.for_lane(LANE_IN)
    second = registry.get(on_102)
    async with db() as s:
        await s.execute(update(m.AnprCamera).where(m.AnprCamera.id == row).values(enabled=False))
        await s.commit()
    await cams.reload()

    assert second is not first and cams.status() == []
    assert cams.for_lane(LANE_IN) == LANE_IN.anpr_camera
    assert registry.get(on_102) is not second  # the stream on channel 102 was closed


async def test_a_password_sealed_with_another_key_reads_as_none(
    db: Sessions, face_key: bytes
) -> None:
    await add_camera(db, bytes(32))  # sealed under another site's key
    cams = AnprCameras(db, face_key, _registry())

    await cams.reload()

    assert cams.for_lane(LANE_IN).url.startswith("rtsp://admin@192.168.1.64")
    assert cams.status()[0].has_password is False


async def test_a_camera_on_a_deleted_lane_is_left_out(db: Sessions, face_key: bytes) -> None:
    await add_camera(db, face_key)
    async with db() as s:
        await s.execute(update(m.Lane).where(m.Lane.code == "IN-1").values(deleted_at=func.now()))
        await s.commit()
    cams = AnprCameras(db, face_key, _registry())

    await cams.reload()

    assert cams.status() == [] and cams.for_lane(LANE_IN) == LANE_IN.anpr_camera


async def test_a_camera_with_a_password_gives_the_lane_its_pictures_kept_across_reloads(
    db: Sessions, face_key: bytes
) -> None:
    row = await add_camera(db, face_key)
    cams = AnprCameras(db, face_key, _registry())

    await cams.reload()
    snap = cams.snapshot_for(LANE_IN)
    await cams.reload()
    kept = cams.snapshot_for(LANE_IN)
    async with db() as s:
        await s.execute(
            update(m.AnprCamera).where(m.AnprCamera.id == row).values(host="10.43.0.11")
        )
        await s.commit()
    await cams.reload()
    moved = cams.snapshot_for(LANE_IN)

    assert snap is not None and kept is snap
    assert (
        snap.url
        == "http://192.168.1.64:80/ISAPI/Streaming/channels/101/picture?videoResolutionWidth=1920&videoResolutionHeight=1080"
    )
    assert moved is not None and moved is not snap and "10.43.0.11" in moved.url
    assert cams.snapshot_for(LANE_OUT) is None


async def test_a_camera_without_a_password_is_read_off_the_stream(
    db: Sessions, face_key: bytes
) -> None:
    await add_camera(db, face_key, password=None)
    cams = AnprCameras(db, face_key, _registry())

    await cams.reload()

    assert cams.snapshot_for(LANE_IN) is None


async def test_a_camera_s_read_area_reaches_its_lane_and_a_bad_one_reads_the_whole_picture(
    db: Sessions, face_key: bytes
) -> None:
    row = await add_camera(db, face_key)
    area = {"x": 0.25, "y": 0.5, "w": 0.5, "h": 0.4}
    async with db() as s:
        await s.execute(update(m.AnprCamera).where(m.AnprCamera.id == row).values(read_area=area))
        await s.commit()
    cams = AnprCameras(db, face_key, _registry())

    await cams.reload()
    assert cams.area_for(LANE_IN) == ReadArea(x=0.25, y=0.5, w=0.5, h=0.4)
    assert cams.area_for(LANE_OUT) is None

    async with db() as s:  # hand-edited past the frame: refused, the lane reads all of it
        bad = {"x": 0.8, "y": 0, "w": 0.5, "h": 1}
        await s.execute(update(m.AnprCamera).where(m.AnprCamera.id == row).values(read_area=bad))
        await s.commit()
    await cams.reload()
    assert cams.area_for(LANE_IN) is None

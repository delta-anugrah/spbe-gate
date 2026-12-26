"""The lanes' plate cameras set on the Kamera ANPR page (anpr_cameras; ADR 0004): a CCTV (Hikvision
or Dahua) read over RTSP, its password sealed by the edge (devices/secrets.py). reload() follows the
page's changes and closes a stream whose address changed; a lane with no camera there keeps its
config anpr_camera."""

import asyncio
import logging
from dataclasses import dataclass
from urllib.parse import quote

from cryptography.exceptions import InvalidTag
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from spbe_edge.config import CameraConfig, LaneConfig
from spbe_edge.db.models import AnprCamera
from spbe_edge.db.repo import anpr_setup, move_device
from spbe_edge.devices.camera import CameraRegistry, CaptureSource
from spbe_edge.devices.finder import Finder
from spbe_edge.devices.secrets import device_key, open_secret
from spbe_edge.devices.snapshot import SnapshotSource
from spbe_edge.vision.anpr.area import ReadArea

log = logging.getLogger(__name__)
RELOAD_S = 5.0  # how soon a change saved on the page reaches the lanes


# channel is stored as Hikvision numbers: 101 the main stream, 102 the sub stream
STREAM = {
    "hikvision": "/Streaming/Channels/{channel}",
    "dahua": "/cam/realmonitor?channel=1&subtype={subtype}",
}


def rtsp_url(
    host: str, port: int, username: str, password: str | None, channel: int, brand: str
) -> str:
    """The camera's main (101) or sub (102) stream, in its brand's RTSP path."""
    login = quote(username, safe="") + (f":{quote(password, safe='')}" if password else "")
    path = STREAM[brand].format(channel=channel, subtype=int(channel != 101))
    return f"rtsp://{login}@{host}:{port}{path}"


@dataclass(frozen=True)
class CameraStatus:
    code: str
    lane: str
    has_password: bool
    live: bool  # its stream gives frames


class AnprCameras:
    def __init__(
        self,
        sessions: async_sessionmaker[AsyncSession],
        face_key: bytes,
        cameras: CameraRegistry,
        finder: Finder | None = None,
    ) -> None:
        self._sessions, self._key, self._cameras = sessions, device_key(face_key), cameras
        self._finder = finder
        self._by_lane: dict[str, tuple[str, CameraConfig, bool]] = {}  # code, camera, password
        # lane -> (login, pictures): kept while the login stays, so its HTTP client lives on
        self._snaps: dict[str, tuple[tuple[str, str, str, str], SnapshotSource]] = {}
        # code -> host, port, username, password, brand: the recording's streams, switched-on only
        self._logins: dict[str, tuple[str, int, str, str | None, str]] = {}
        self._areas: dict[str, ReadArea] = {}  # lane -> its camera's read area, when set
        self._bad_areas: set[str] = set()  # codes already warned about, not every reload
        self.loaded = asyncio.Event()  # set by the first reload: for_lane follows the page now

    def for_lane(self, lane: LaneConfig) -> CameraConfig:
        found = self._by_lane.get(lane.id)
        return found[1] if found else lane.anpr_camera

    def missing(self, lane: LaneConfig) -> bool:
        """The page has plate cameras, but none for this lane: at UJBS only gate IN has one."""
        return bool(self._by_lane) and lane.id not in self._by_lane

    def area_for(self, lane: LaneConfig) -> ReadArea | None:
        """The part of the lane camera's picture the plate read looks at; None: all of it."""
        return self._areas.get(lane.id)

    def snapshot_for(self, lane: LaneConfig) -> SnapshotSource | None:
        """The lane's still pictures for the plate read; None: read the stream (no page camera,
        or no password to sign in with)."""
        found = self._snaps.get(lane.id)
        return found[1] if found else None

    def stream_urls(self, channel: int) -> dict[str, str]:
        """code -> the camera's stream on this channel, whatever channel the plate read uses."""
        return {
            code: rtsp_url(host, port, user, password, channel, brand)
            for code, (host, port, user, password, brand) in self._logins.items()
        }

    async def run(self) -> None:
        """reload() every RELOAD_S, then each picture camera kept awake (keep_warm), until
        cancelled."""
        while True:
            try:
                await self.reload()
            except Exception:  # the DB away for a moment: keep the cameras as they are, retry
                log.exception("ANPR cameras reload failed")
            await asyncio.gather(*(snap.keep_warm() for _, snap in self._snaps.values()))
            await asyncio.sleep(RELOAD_S)

    async def reload(self) -> None:
        async with self._sessions() as s:
            rows = await anpr_setup(s)
        wanted = {lane: self._camera(cam) for lane, cam in rows}
        self._logins = {
            c.code: (c.host, c.port, c.username, self._password(c), c.brand)
            for _, c in rows
            if c.recording
        }
        self._areas = {lane: area for lane, cam in rows if (area := self._area(cam)) is not None}
        await self._snapshots(rows)
        kept = {cfg.url for _, cfg, _ in wanted.values()}
        # swapped first: the plate read keeping a lane's camera open must not reopen a dropped one
        before, self._by_lane = self._by_lane, wanted
        for _, old, _ in before.values():
            if old.url not in kept:
                await asyncio.to_thread(self._cameras.drop, old)  # its thread may take seconds
        self.loaded.set()
        await self._find([(cam, wanted[lane][1]) for lane, cam in rows])

    async def _find(self, cams: list[tuple[AnprCamera, CameraConfig]]) -> None:
        """An open stream with no frames: the camera's new IP onto its row, which the next reload
        opens (and the Kamera ANPR page shows). A stream not opened yet is not known to be down."""
        if self._finder is None:
            return
        live = self.health()
        for cam, cfg in cams:
            if not isinstance(self._cameras.peek(cfg), CaptureSource):
                continue
            key = f"anpr:{cam.code}"
            if live.get(cam.code):
                self._finder.learn(key, cam.host)
            elif (new := await self._finder.relocate(key, cam.host)) is not None:
                async with self._sessions() as s:
                    await move_device(s, AnprCamera, cam.code, cam.host, new)
                    await s.commit()

    def status(self) -> list[CameraStatus]:
        out = []
        for lane, (code, cfg, has_password) in sorted(self._by_lane.items()):
            source = self._cameras.get(cfg)  # opens the stream: the page shows whether it answers
            live = not isinstance(source, CaptureSource) or source.latest() is not None
            out.append(CameraStatus(code, lane, has_password, live))
        return out

    def health(self) -> dict[str, bool]:
        """code -> live, for /health (polled by every page): never opens a stream. The plate read
        opens a lane's stream at startup (or the Kamera ANPR page does); until then it is not known
        to be down. An open one is live while it has a fresh frame (camera.FRAME_MAX_AGE_S)."""
        out: dict[str, bool] = {}
        for code, cfg, _ in self._by_lane.values():
            source = self._cameras.peek(cfg)
            if not isinstance(source, CaptureSource):
                out[code] = True
                continue
            out[code] = source.latest() is not None  # RTSP has no idle_s: reading opens nothing
        return out

    async def _snapshots(self, rows: list[tuple[str, AnprCamera]]) -> None:
        old, self._snaps = self._snaps, {}
        for lane, cam in rows:
            if (password := self._password(cam)) is None:
                continue
            login = (cam.host, cam.username, password, cam.brand)
            kept = old.pop(lane, None)
            if kept is not None and kept[0] == login:
                self._snaps[lane] = kept
                continue
            if kept is not None:
                await kept[1].aclose()
            source = SnapshotSource(cam.host, cam.username, password, brand=cam.brand)
            self._snaps[lane] = (login, source)
        for _, snap in old.values():  # lanes that lost their camera
            await snap.aclose()

    def _camera(self, cam: AnprCamera) -> tuple[str, CameraConfig, bool]:
        password = self._password(cam)
        url = rtsp_url(cam.host, cam.port, cam.username, password, cam.channel, cam.brand)
        return cam.code, CameraConfig(url=url, driver="rtsp"), password is not None

    def _area(self, cam: AnprCamera) -> ReadArea | None:
        if cam.read_area is None:
            return None
        try:
            return ReadArea.model_validate(cam.read_area)
        except ValidationError:  # only a hand-edited row: the page saves none it would refuse
            if cam.code not in self._bad_areas:
                self._bad_areas.add(cam.code)
                log.warning(
                    "ANPR camera %s: read area %s is not valid, reading the whole picture",
                    cam.code,
                    cam.read_area,
                )
            return None

    def _password(self, cam: AnprCamera) -> str | None:
        if cam.password_enc is None:
            return None
        try:
            return open_secret(cam.password_enc, self._key, cam.id)
        except InvalidTag:  # sealed under another FACE_TEMPLATE_KEY: set it again on the page
            log.warning("ANPR camera %s: its password does not open with this key", cam.code)
            return None

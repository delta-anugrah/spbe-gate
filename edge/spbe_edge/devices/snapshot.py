"""A camera's still picture over HTTP (Hikvision ISAPI, Dahua CGI), for the plate read: a
full-resolution JPEG has none of the smearing a compressed RTSP frame shows on a moving truck or a
lost packet. The live view keeps the RTSP stream; this source only answers frames()."""

import asyncio
import contextlib
import logging
import time
from collections.abc import Callable
from datetime import UTC, datetime

import cv2
import httpx
import numpy as np

from spbe_edge.devices.base import FrameSource, Image

log = logging.getLogger(__name__)

TIMEOUT_S = 2.0
# stream only this long after a failed picture: IN-1's first one after idle took 10 s (2026-12-21)
REST_S = 10.0
# keep_warm() fetches a picture when none was fetched for this long, so a truck's is not that one.
WARM_S = 60.0
# shortcut: the camera's web port is taken as 80; add a column on anpr_cameras if a site moves it
HTTP_PORT = 80
# shortcut: 1920x1080 fixed (no size gave 640x360 on pc-spbe-01); read the stream's if it varies
SIZE = "videoResolutionWidth=1920&videoResolutionHeight=1080"


PICTURE = {
    "hikvision": f"/ISAPI/Streaming/channels/101/picture?{SIZE}",
    "dahua": "/cgi-bin/snapshot.cgi?channel=1",  # the main stream's size (2560x1440 on HFW1431S1)
}


def snapshot_url(host: str, brand: str = "hikvision") -> str:
    """The main stream's picture at full size, whatever stream the live view uses."""
    return f"http://{host}:{HTTP_PORT}{PICTURE[brand]}"


class SnapshotSource:
    """frames() fetches n pictures interval_ms apart; a failed fetch raises, so the caller can fall
    back to the stream. latest() answers the last picture fetched, never fetching."""

    def __init__(
        self,
        host: str,
        username: str,
        password: str,
        client: httpx.AsyncClient | None = None,
        now: Callable[[], float] = time.monotonic,
        brand: str = "hikvision",
    ) -> None:
        self.host = host
        self.url = snapshot_url(host, brand)
        self._auth = httpx.DigestAuth(username, password)
        self._client = client
        self._now = now
        self._latest: tuple[Image, datetime] | None = None
        self._rest_until = 0.0
        self._fetched_at = -WARM_S  # never: the first keep_warm() fetches

    def latest(self) -> tuple[Image, datetime] | None:
        return self._latest

    async def frames(self, n: int, interval_ms: int) -> list[tuple[Image, datetime]]:
        """Raises at once, without asking the camera, for REST_S after a failed picture."""
        if self._now() < self._rest_until:
            raise SnapshotResting(self.host)
        out = []
        started = self._now()
        try:
            for k in range(n):
                if k:
                    await asyncio.sleep(interval_ms / 1000)
                out.append(await self._fetch())
        except Exception as e:
            self._rest_until = self._now() + REST_S
            log.warning("picture from %s failed after %.1f s (%s): the stream for %.0f s",
                        self.host, self._now() - started, type(e).__name__, REST_S)  # fmt: skip
            raise
        return out

    async def keep_warm(self) -> None:
        """One picture when none was fetched for WARM_S; never raises (frames() logs a failure)."""
        if self._now() - self._fetched_at >= WARM_S:
            with contextlib.suppress(Exception):
                await self.frames(1, 0)

    async def _fetch(self) -> tuple[Image, datetime]:
        self._fetched_at = self._now()
        if self._client is None:
            self._client = httpx.AsyncClient(timeout=TIMEOUT_S)
        res = await self._client.get(self.url, auth=self._auth)
        res.raise_for_status()
        img = cv2.imdecode(np.frombuffer(res.content, np.uint8), cv2.IMREAD_COLOR)
        if img is None:
            raise ValueError(f"not a JPEG from {self.url}")
        self._latest = (np.asarray(img, np.uint8), datetime.now(UTC))
        return self._latest

    async def aclose(self) -> None:
        if self._client is not None:
            await self._client.aclose()


class SnapshotResting(RuntimeError):
    """The camera's picture failed less than REST_S ago: read the stream meanwhile."""


class PictureOrStream:
    """The plate read's frames for a lane with a picture camera: its pictures, or the stream's
    frames when a picture fails or rests. Used by the local read and Claude's tries alike."""

    def __init__(self, picture: FrameSource, stream: FrameSource) -> None:
        self.picture, self.stream = picture, stream

    def latest(self) -> tuple[Image, datetime] | None:
        return self.picture.latest() or self.stream.latest()

    async def frames(self, n: int, interval_ms: int) -> list[tuple[Image, datetime]]:
        try:
            return await self.picture.frames(n, interval_ms)
        except Exception:  # logged by the picture itself
            return await self.stream.frames(n, interval_ms)

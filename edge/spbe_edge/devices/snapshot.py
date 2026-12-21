"""A Hikvision camera's still picture over ISAPI, for the plate read: a full-resolution JPEG has
none of the smearing a compressed RTSP frame shows on a moving truck or a lost packet. The live view
keeps the RTSP stream; this source only answers frames()."""

import asyncio
from datetime import UTC, datetime

import cv2
import httpx
import numpy as np

from spbe_edge.devices.base import Image

TIMEOUT_S = 2.0
# shortcut: the camera's web port is taken as 80; add a column on anpr_cameras if a site moves it
HTTP_PORT = 80
# without a size the camera answers 640x360 (pc-spbe-01, 2026-12-21), its main stream 1080p;
# shortcut: fixed at the main stream's 1920x1080, read it from /ISAPI/Streaming/channels/101 if a
# camera streams another size
SIZE = "videoResolutionWidth=1920&videoResolutionHeight=1080"


def snapshot_url(host: str, channel: int = 101) -> str:
    """The main stream's picture (channel 101) at full size, whatever stream the live view uses."""
    return f"http://{host}:{HTTP_PORT}/ISAPI/Streaming/channels/{channel}/picture?{SIZE}"


class SnapshotSource:
    """frames() fetches n pictures interval_ms apart; a failed fetch raises, so the caller can fall
    back to the stream. latest() answers the last picture fetched, never fetching."""

    def __init__(
        self, host: str, username: str, password: str, client: httpx.AsyncClient | None = None
    ) -> None:
        self.url = snapshot_url(host)
        self._auth = httpx.DigestAuth(username, password)
        self._client = client
        self._latest: tuple[Image, datetime] | None = None

    def latest(self) -> tuple[Image, datetime] | None:
        return self._latest

    async def frames(self, n: int, interval_ms: int) -> list[tuple[Image, datetime]]:
        out = []
        for k in range(n):
            if k:
                await asyncio.sleep(interval_ms / 1000)
            out.append(await self._fetch())
        return out

    async def _fetch(self) -> tuple[Image, datetime]:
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

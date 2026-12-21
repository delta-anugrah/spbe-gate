"""The plate camera's still pictures over ISAPI (devices/snapshot.py): a full-resolution JPEG per
frame, signed in by digest; anything else raises so the plate read falls back to the stream."""

import cv2
import httpx
import numpy as np
import pytest

from spbe_edge.devices.snapshot import SnapshotSource, snapshot_url

JPEG = bytes(cv2.imencode(".jpg", np.full((1440, 2560, 3), 90, np.uint8))[1])


def _source(handler: httpx.MockTransport) -> SnapshotSource:
    return SnapshotSource("10.43.0.11", "admin", "p@ss", httpx.AsyncClient(transport=handler))


def test_the_picture_is_the_main_stream_s() -> None:
    assert snapshot_url("10.43.0.11") == (
        "http://10.43.0.11:80/ISAPI/Streaming/channels/101/picture"
        "?videoResolutionWidth=1920&videoResolutionHeight=1080"
    )


async def test_frames_are_full_resolution_pictures_signed_in_by_digest() -> None:
    seen: list[httpx.Request] = []

    def answer(req: httpx.Request) -> httpx.Response:
        seen.append(req)
        if "authorization" not in req.headers:
            challenge = 'Digest realm="cam", nonce="abc", qop="auth"'
            return httpx.Response(401, headers={"www-authenticate": challenge})
        return httpx.Response(200, content=JPEG, headers={"content-type": "image/jpeg"})

    src = _source(httpx.MockTransport(answer))
    assert src.latest() is None

    frames = await src.frames(3, 0)

    assert [img.shape for img, _ in frames] == [(1440, 2560, 3)] * 3
    assert seen[-1].headers["authorization"].startswith('Digest username="admin"')
    assert seen[-1].url.path == "/ISAPI/Streaming/channels/101/picture"
    assert seen[-1].url.params["videoResolutionWidth"] == "1920"
    assert src.latest() is not None


@pytest.mark.parametrize(
    "res",
    [httpx.Response(401), httpx.Response(200, content=b"<html>login</html>")],
    ids=["wrong password", "not a picture"],
)
async def test_no_picture_raises(res: httpx.Response) -> None:
    src = _source(httpx.MockTransport(lambda _req: res))

    with pytest.raises((httpx.HTTPStatusError, ValueError)):
        await src.frames(1, 0)

"""The plate camera's still pictures over ISAPI (devices/snapshot.py): a full-resolution JPEG per
frame, signed in by digest; anything else raises so the plate read falls back to the stream."""

import cv2
import httpx
import numpy as np
import pytest
from helpers import ListSource

from spbe_edge.devices.snapshot import (
    REST_S,
    WARM_S,
    PictureOrStream,
    SnapshotResting,
    SnapshotSource,
    snapshot_url,
)

JPEG = bytes(cv2.imencode(".jpg", np.full((1440, 2560, 3), 90, np.uint8))[1])


def _source(handler: httpx.MockTransport) -> SnapshotSource:
    return SnapshotSource("10.43.0.11", "admin", "p@ss", httpx.AsyncClient(transport=handler))


def test_the_picture_is_the_main_stream_s() -> None:
    assert snapshot_url("10.43.0.11") == (
        "http://10.43.0.11:80/ISAPI/Streaming/channels/101/picture"
        "?videoResolutionWidth=1920&videoResolutionHeight=1080"
    )
    assert snapshot_url("192.168.1.108", "dahua") == (
        "http://192.168.1.108:80/cgi-bin/snapshot.cgi?channel=1"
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


class Clock:
    def __init__(self) -> None:
        self.t = 1000.0

    def __call__(self) -> float:
        return self.t


def _counted(answers: list[httpx.Response]) -> tuple[httpx.MockTransport, list[int]]:
    calls = [0]

    def answer(_req: httpx.Request) -> httpx.Response:
        calls[0] += 1
        return answers[min(calls[0], len(answers)) - 1]

    return httpx.MockTransport(answer), calls


OK = httpx.Response(200, content=JPEG, headers={"content-type": "image/jpeg"})


async def test_a_failed_picture_rests_the_camera_then_it_is_asked_again() -> None:
    clock = Clock()
    transport, calls = _counted([httpx.Response(500), OK])
    src = SnapshotSource("10.43.0.11", "admin", "x", httpx.AsyncClient(transport=transport), clock)

    with pytest.raises(httpx.HTTPStatusError):
        await src.frames(1, 0)
    clock.t += REST_S - 1
    with pytest.raises(SnapshotResting):  # no request: the stream reads meanwhile
        await src.frames(1, 0)
    assert calls[0] == 1
    clock.t += 1
    assert len(await src.frames(1, 0)) == 1
    assert calls[0] == 2


async def test_keep_warm_fetches_only_after_a_quiet_spell_and_never_raises() -> None:
    clock = Clock()
    transport, calls = _counted([httpx.Response(500), OK])
    src = SnapshotSource("10.43.0.11", "admin", "x", httpx.AsyncClient(transport=transport), clock)

    await src.keep_warm()  # first: fetched, failed, not raised
    await src.keep_warm()  # just fetched: nothing
    assert calls[0] == 1
    clock.t += WARM_S
    await src.keep_warm()
    assert calls[0] == 2 and src.latest() is not None


async def test_picture_or_stream_reads_the_stream_when_the_picture_fails() -> None:
    clock = Clock()
    transport, _ = _counted([httpx.Response(500)])
    src = SnapshotSource("10.43.0.11", "admin", "x", httpx.AsyncClient(transport=transport), clock)
    frame = np.full((10, 10, 3), 5, np.uint8)
    either = PictureOrStream(src, ListSource([frame]))

    ((img, _ts),) = await either.frames(1, 0)
    assert img.shape == (10, 10, 3)
    assert either.latest() is not None  # the stream's, the picture has none

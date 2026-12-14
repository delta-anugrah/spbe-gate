"""Face enrollment and face test over the edge API: real DB (seeded), scripted face models and a
scripted camera, so every outcome is deterministic."""

import asyncio
import io
import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import cv2
import httpx
import numpy as np
import pytest
from helpers import ListSource, Scripted, face_box, textured
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from test_outbox import sent

from spbe_edge.api import face as face_api
from spbe_edge.api.app import create_app
from spbe_edge.api.deps import Services
from spbe_edge.config import load_config
from spbe_edge.db import models as m
from spbe_edge.devices.base import Image
from spbe_edge.devices.camera import CameraRegistry, CaptureSource
from spbe_edge.devices.tablet import TabletSource
from spbe_edge.vision.face.crypto import decrypt_template
from spbe_edge.vision.face.quality import Quality
from spbe_edge.vision.face.verifier import FrameAnalysis

CFG = load_config(Path(__file__).parents[1] / "config.example.yaml")
A = (1.0, 0.0, 0.0)
FACE, NO_FACE, LOW_LIVE = 1, 2, 3  # frame tags understood by the scripted models
SCRIPT = {FACE: (1, A, 0.95), NO_FACE: (0, A, 0.95), LOW_LIVE: (1, A, 0.55)}
Sessions = async_sessionmaker[AsyncSession]


def frames(tag: int, n: int) -> list[Image]:
    return [textured(tag=tag, seed=i) for i in range(n)]


@dataclass
class Api:
    http: httpx.AsyncClient
    camera: ListSource
    db: Sessions

    async def crew_id(self, code: str) -> uuid.UUID:
        async with self.db() as s:
            crew = await s.scalar(select(m.Crew).where(m.Crew.code == code))
            assert crew is not None
            return crew.id

    async def templates(self, crew_id: uuid.UUID) -> list[m.FaceTemplate]:
        async with self.db() as s:
            rows = await s.scalars(select(m.FaceTemplate).where(m.FaceTemplate.crew_id == crew_id))
            return list(rows)


@pytest.fixture
async def api(db: Sessions, face_key: bytes, monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[Api]:
    monkeypatch.setattr(face_api, "CAPTURE_GAP_S", 0.0)
    monkeypatch.setattr(face_api, "CAPTURE_TIMEOUT_S", 0.5)
    camera = ListSource([])
    services = Services(
        cfg=CFG,
        sessions=db,
        face=Scripted(SCRIPT).engine(),
        cameras=CameraRegistry(lambda _cfg: camera),
        face_key=face_key,
    )
    app = create_app(services)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://edge"
    ) as http:
        yield Api(http, camera, db)


async def test_lists_crews_with_consent_and_enrolled_templates(api: Api) -> None:
    r = await api.http.get("/api/crews")

    assert r.status_code == 200
    crews = {c["code"]: c for c in r.json()}
    assert set(crews) == {"AMT-001", "AMT-002", "DRV-001", "DRV-002"}
    assert crews["AMT-001"]["consent"] is True
    assert crews["AMT-001"]["company_code"] == "TRP-001"
    assert crews["AMT-001"]["templates"] == 0  # seed templates are for sface, not the active model


async def test_new_crew_gets_the_next_code_of_its_role(api: Api) -> None:
    body = {"name": "Andi Saputra", "role": "AMT", "company_code": "TRP-001", "consent": True}

    r = await api.http.post("/api/crews", json=body)

    assert r.status_code == 201
    assert (r.json()["code"], r.json()["consent"], r.json()["templates"]) == ("AMT-003", True, 0)


@pytest.mark.parametrize(
    ("role", "company"), [("DRIVER", "TRP-001"), ("AMT", "AGT-001"), ("AMT", "XXX-999")]
)
async def test_crew_must_belong_to_a_company_that_fits_its_role(
    api: Api, role: str, company: str
) -> None:
    body = {"name": "Andi Saputra", "role": role, "company_code": company, "consent": True}

    assert (await api.http.post("/api/crews", json=body)).status_code == 422


async def test_deleting_a_crew_removes_it_and_its_face_data(api: Api) -> None:
    crew_id = await api.crew_id("AMT-001")
    api.camera.play(frames(FACE, 6))
    assert (await api.http.post(f"/api/crews/{crew_id}/enroll")).status_code == 200

    r = await api.http.delete(f"/api/crews/{crew_id}")

    assert r.status_code == 204
    assert "AMT-001" not in {c["code"] for c in (await api.http.get("/api/crews")).json()}
    assert await api.templates(crew_id) == []
    assert (await api.http.delete(f"/api/crews/{crew_id}")).status_code == 404


async def test_a_deleted_crew_is_not_recognized(api: Api) -> None:
    crew_id = await api.crew_id("AMT-001")
    api.camera.play(frames(FACE, 6))
    assert (await api.http.post(f"/api/crews/{crew_id}/enroll")).status_code == 200
    async with api.db() as s, s.begin():  # deleted elsewhere (central sync): templates still there
        crew = await s.get(m.Crew, crew_id)
        assert crew is not None
        crew.deleted_at = datetime.now(UTC)

    r = await api.http.post("/api/face/verify", json={"timeout_s": 0.3})

    assert r.status_code == 409
    assert r.json()["detail"]["reason"] == "NO_ENROLLED_FACE"


@pytest.mark.parametrize(
    ("during_capture", "status"),
    [("DELETE /api/crews/{id}", 404), ("PUT /api/crews/{id}/consent", 409)],
)
async def test_no_templates_for_a_crew_deleted_or_unconsented_during_the_capture(
    api: Api, monkeypatch: pytest.MonkeyPatch, during_capture: str, status: int
) -> None:
    monkeypatch.setattr(face_api, "CAPTURE_GAP_S", 0.1)  # the capture now takes ~0.5 s
    monkeypatch.setattr(face_api, "CAPTURE_TIMEOUT_S", 5.0)
    crew_id = await api.crew_id("AMT-001")
    api.camera.play(frames(FACE, 6))
    method, path = during_capture.replace("{id}", str(crew_id)).split()

    enroll = asyncio.create_task(api.http.post(f"/api/crews/{crew_id}/enroll"))
    await asyncio.sleep(0.15)
    assert (await api.http.request(method, path, json={"consent": False})).is_success
    r = await enroll

    assert r.status_code == status
    assert await api.templates(crew_id) == []


async def test_enroll_refuses_a_crew_without_biometric_consent(api: Api) -> None:
    body = {"name": "Tanpa Izin", "role": "DRIVER", "company_code": "AGT-001", "consent": False}
    crew = (await api.http.post("/api/crews", json=body)).json()
    api.camera.play(frames(FACE, 6))

    r = await api.http.post(f"/api/crews/{crew['id']}/enroll")

    assert r.status_code == 409
    assert await api.templates(uuid.UUID(crew["id"])) == []


async def test_enroll_from_camera_replaces_all_templates_with_encrypted_ones(
    api: Api, face_key: bytes
) -> None:
    crew_id = await api.crew_id("AMT-001")
    api.camera.play(frames(FACE, 6))

    r = await api.http.post(f"/api/crews/{crew_id}/enroll")

    assert r.status_code == 200 and r.json() == {"templates": 5}
    templates = await api.templates(crew_id)
    assert len(templates) == 5 and {t.model_name for t in templates} == {"scripted"}
    vector = np.frombuffer(
        decrypt_template(templates[0].embedding_enc, face_key, crew_id), np.float32
    )
    np.testing.assert_allclose(vector, A)


REGISTER = {"name": "Andi Saputra", "role": "AMT", "company_code": "TRP-001", "consent": True}


async def test_crew_writes_stay_on_the_pc(api: Api) -> None:
    """bpt contract v1 section 11 (migration 0004): no crew row leaves the PC."""
    crew = (await api.http.post("/api/crews", json=REGISTER)).json()
    crew_id = uuid.UUID(crew["id"])
    await api.http.put(f"/api/crews/{crew_id}/consent", json={"consent": False})
    await api.http.delete(f"/api/crews/{crew_id}")

    async with api.db() as s:
        assert await sent(s, "crews", crew_id) == []


async def test_consent_withdrawn_goes_out_without_face_data(api: Api) -> None:
    crew_id = await api.crew_id("AMT-001")
    api.camera.play(frames(FACE, 6))
    assert (await api.http.post(f"/api/crews/{crew_id}/enroll")).status_code == 200

    r = await api.http.put(f"/api/crews/{crew_id}/consent", json={"consent": False})

    assert r.status_code == 200
    assert await api.templates(crew_id) == []
    async with api.db() as s:
        assert await sent(s, "crews", crew_id) == []  # nothing of the crew leaves the PC


async def test_crew_name_refuses_unsafe_text(api: Api) -> None:
    r = await api.http.post("/api/crews", json=REGISTER | {"name": "Budi & Sons"})

    assert (r.status_code, r.json()["detail"]) == (422, {"reason": "UNSAFE_TEXT"})
    async with api.db() as s:
        assert await s.scalar(select(m.Crew).where(m.Crew.name == "Budi & Sons")) is None


async def test_register_takes_the_face_first_then_saves_it_with_the_new_crew(
    api: Api, face_key: bytes
) -> None:
    api.camera.play(frames(FACE, 6))

    draft = await api.http.post("/api/face/drafts?lane=IN-1", json={"consent": True})
    crews_before = await api.http.get("/api/crews")
    body = REGISTER | {"face_token": draft.json()["token"]}
    created = await api.http.post("/api/crews", json=body)
    again = await api.http.post("/api/crews", json=body)

    assert draft.status_code == 201 and draft.json()["templates"] == 5
    assert len(crews_before.json()) == 4  # the capture alone saves nothing
    crew = created.json()
    assert created.status_code == 201
    assert (crew["code"], crew["consent"], crew["templates"]) == ("AMT-003", True, 5)
    crew_id = uuid.UUID(crew["id"])
    stored = await api.templates(crew_id)
    vector = np.frombuffer(decrypt_template(stored[0].embedding_enc, face_key, crew_id), np.float32)
    np.testing.assert_allclose(vector, A)  # encrypted for this crew: its id is the AAD
    assert (again.status_code, again.json()["detail"]["reason"]) == (409, "FACE_DRAFT_GONE")


async def test_a_face_is_only_taken_with_consent(api: Api) -> None:
    api.camera.play(frames(FACE, 6))

    r = await api.http.post("/api/face/drafts?lane=IN-1", json={"consent": False})

    assert (r.status_code, r.json()["detail"]["reason"]) == (409, "NO_CONSENT")


async def test_a_rejected_form_keeps_the_captured_face(api: Api) -> None:
    api.camera.play(frames(FACE, 6))
    draft = await api.http.post("/api/face/drafts?lane=IN-1", json={"consent": True})
    body = REGISTER | {"face_token": draft.json()["token"]}

    wrong = await api.http.post("/api/crews", json=body | {"company_code": "AGT-001"})  # agent
    no_consent = await api.http.post("/api/crews", json=body | {"consent": False})
    fixed = await api.http.post("/api/crews", json=body)

    assert wrong.json()["detail"]["reason"] == "COMPANY_ROLE_MISMATCH"
    assert (no_consent.status_code, no_consent.json()["detail"]["reason"]) == (409, "NO_CONSENT")
    assert fixed.status_code == 201 and fixed.json()["templates"] == 5


async def test_enroll_says_why_the_camera_never_gave_a_good_photo(api: Api) -> None:
    crew_id = await api.crew_id("AMT-001")
    api.camera.play(frames(NO_FACE, 6))

    r = await api.http.post(f"/api/crews/{crew_id}/enroll")

    assert r.status_code == 422 and r.json()["detail"]["reason"] == "NO_FACE"
    assert len(await api.templates(crew_id)) == 2  # the old templates stay


async def test_enroll_failure_names_the_face_problem_with_counts_and_best_scores(
    api: Api,
) -> None:
    crew_id = await api.crew_id("AMT-001")
    api.camera.play(frames(LOW_LIVE, 4) + frames(NO_FACE, 1))  # a face, never live enough

    r = await api.http.post(f"/api/crews/{crew_id}/enroll")

    detail = r.json()["detail"]
    assert r.status_code == 422 and detail["reason"] == "NOT_LIVE"  # not the last frame's NO_FACE
    assert detail["frames"] == {"NOT_LIVE": 4, "NO_FACE": 1}
    assert detail["best_live"] == pytest.approx(0.55) and detail["best_blur"] > 0


async def test_enroll_from_uploaded_photos(api: Api) -> None:
    crew_id = await api.crew_id("DRV-001")
    pngs = [
        cv2.imencode(".png", img)[1].tobytes() for img in frames(FACE, 3)
    ]  # lossless: keeps tags
    files = [("photos", (f"{i}.png", io.BytesIO(p), "image/png")) for i, p in enumerate(pngs)]

    r = await api.http.post(f"/api/crews/{crew_id}/enroll", files=files)

    assert r.status_code == 200 and r.json() == {"templates": 3}


async def test_face_test_recognizes_the_enrolled_crew(api: Api) -> None:
    crew_id = await api.crew_id("AMT-002")
    api.camera.play(frames(FACE, 6))
    assert (await api.http.post(f"/api/crews/{crew_id}/enroll")).status_code == 200
    api.camera.play(frames(FACE, 8))

    r = await api.http.post("/api/face/verify", json={"timeout_s": 3})

    assert r.status_code == 200
    assert (r.json()["reason"], r.json()["crew"]["code"]) == ("MATCH", "AMT-002")
    assert r.json()["score"] > 0.99 and r.json()["live_score"] == 0.95


async def test_face_test_without_any_enrolled_face_is_refused(api: Api) -> None:
    api.camera.play(frames(FACE, 8))

    r = await api.http.post("/api/face/verify", json={"timeout_s": 1})

    assert r.status_code == 409  # seed templates belong to another model (sface), not "scripted"


async def test_deleting_the_face_removes_every_template(api: Api) -> None:
    crew_id = await api.crew_id("AMT-001")

    r = await api.http.delete(f"/api/crews/{crew_id}/face")

    assert r.status_code == 204 and await api.templates(crew_id) == []


async def test_withdrawing_consent_also_deletes_the_face(api: Api) -> None:
    crew_id = await api.crew_id("AMT-001")

    r = await api.http.put(f"/api/crews/{crew_id}/consent", json={"consent": False})

    assert r.status_code == 200
    assert (r.json()["consent"], r.json()["templates"]) == (False, 0)
    assert await api.templates(crew_id) == []


async def test_unknown_crew_is_404(api: Api) -> None:
    assert (await api.http.post(f"/api/crews/{uuid.uuid4()}/enroll")).status_code == 404


async def test_face_cameras_and_health(api: Api) -> None:
    api.camera.play(frames(FACE, 1))

    cameras = await api.http.get("/api/face/cameras")
    health = await api.http.get("/api/health")

    # OUT-1 has no face camera
    assert cameras.json() == [{"lane": "IN-1", "on": True, "tablet": True}]
    expected = {"status": "ok", "db": True, "cameras": {"IN-1": True}, "io": {}}  # no lanes yet
    assert health.json() == expected


@dataclass
class WebcamApi:
    http: httpx.AsyncClient
    webcam: CaptureSource
    opened: list[int | str]  # every attempt to open the device


@pytest.fixture
async def webcam_api(db: Sessions, face_key: bytes) -> AsyncIterator[WebcamApi]:
    """The API over a real CaptureSource whose device never opens: switching and health."""
    opened: list[int | str] = []

    def opener(src: int | str) -> cv2.VideoCapture:
        opened.append(src)
        return cv2.VideoCapture()  # never opened

    webcam = CaptureSource(0, opener=opener, idle_s=60.0)
    services = Services(
        cfg=CFG,
        sessions=db,
        face=Scripted(SCRIPT).engine(),
        cameras=CameraRegistry(lambda _cfg: webcam),
        face_key=face_key,
    )
    transport = httpx.ASGITransport(app=create_app(services))
    try:
        async with httpx.AsyncClient(transport=transport, base_url="http://edge") as http:
            yield WebcamApi(http, webcam, opened)
    finally:
        webcam.stop()


async def test_health_does_not_turn_an_idle_webcam_on(webcam_api: WebcamApi) -> None:
    health = await webcam_api.http.get("/api/health")
    await asyncio.sleep(0.2)  # had health read a frame, the grab thread would be opening it

    assert health.json()["cameras"] == {"IN-1": True}  # no failed open: ready
    assert webcam_api.opened == []  # every page polls health: it must not keep the light on


async def test_a_switched_off_face_camera_refuses_face_test_and_enrollment(
    webcam_api: WebcamApi, db: Sessions
) -> None:
    http = webcam_api.http
    async with db() as s:
        crew_id = await s.scalar(select(m.Crew.id).where(m.Crew.code == "AMT-001"))  # consented

    off = await http.put("/api/face/cameras/IN-1", json={"on": False})
    listed = await http.get("/api/face/cameras")
    test = await http.post("/api/face/verify", json={"lane": "IN-1"})
    enroll = await http.post(f"/api/crews/{crew_id}/enroll?lane=IN-1")
    on = await http.put("/api/face/cameras/IN-1", json={"on": True})

    assert off.json() == {"lane": "IN-1", "on": False, "tablet": True}
    assert listed.json() == [off.json()]
    for r in (test, enroll):  # at once, not after waiting 15-20 s for a face
        assert (r.status_code, r.json()["detail"]["reason"]) == (409, "CAMERA_OFF")
    assert on.json() == {"lane": "IN-1", "on": True, "tablet": True} and webcam_api.webcam.on


async def test_only_a_real_camera_can_be_switched(api: Api) -> None:
    r = await api.http.put("/api/face/cameras/IN-1", json={"on": False})  # a scripted source
    unknown = await api.http.put("/api/face/cameras/XX-9", json={"on": False})

    assert (r.status_code, r.json()["detail"]["reason"]) == (409, "CAMERA_NOT_SWITCHABLE")
    assert unknown.status_code == 404


def test_preview_label_tells_the_crew_what_to_fix_in_indonesian() -> None:
    def label(quality: Quality, live: float = 0.0) -> str:
        return face_api._label(FrameAnalysis(face_box(), quality, live), CFG.face)

    good = Quality(None, 0.0, 100.0, 120.0)
    assert label(good, 0.93) == "Wajah terdeteksi"
    assert label(good, 0.55) == "Mendeteksi..."
    assert label(Quality("TOO_SMALL", 0.0, 100.0, 120.0)) == "Mendekat ke kamera"
    assert label(Quality("BLUR", 0.0, 10.0, 120.0)) == "Buram, diam sebentar"


async def test_preview_stream_sends_jpeg_parts() -> None:
    camera = ListSource(frames(FACE, 1))
    stream = face_api.mjpeg(camera, Scripted(SCRIPT).engine(), CFG.face)

    part = await anext(stream)

    assert part.startswith(b"--frame\r\nContent-Type: image/jpeg\r\n\r\n\xff\xd8")


@pytest.fixture
async def tablet_api(
    db: Sessions, face_key: bytes, monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[tuple[httpx.AsyncClient, TabletSource]]:
    """The API over a real TabletSource, fed through POST /cameras/{lane}/face-frame."""
    monkeypatch.setattr(face_api, "CAPTURE_GAP_S", 0.0)
    tablet = TabletSource()
    services = Services(
        cfg=CFG,
        sessions=db,
        face=Scripted(SCRIPT).engine(),
        cameras=CameraRegistry(lambda _cfg: tablet),
        face_key=face_key,
    )
    transport = httpx.ASGITransport(app=create_app(services))
    async with httpx.AsyncClient(transport=transport, base_url="http://edge") as http:
        yield http, tablet


def _png(img: Image) -> bytes:  # lossless, so the scripted models still read the tag pixel
    return bytes(cv2.imencode(".png", img)[1])


async def test_frames_from_the_tablet_feed_enrollment_and_the_face_check(
    tablet_api: tuple[httpx.AsyncClient, TabletSource], db: Sessions
) -> None:
    http, _ = tablet_api
    async with db() as s:
        crew_id = await s.scalar(select(m.Crew.id).where(m.Crew.code == "AMT-002"))

    async def feed() -> None:  # the tablet sends frames while its face view is open
        for i in range(200):
            frame = _png(textured(tag=FACE, seed=i))
            r = await http.post("/api/cameras/IN-1/face-frame", content=frame)
            assert r.status_code == 204
            await asyncio.sleep(0.01)

    feeding = asyncio.create_task(feed())
    try:
        enroll = await http.post(f"/api/crews/{crew_id}/enroll?lane=IN-1")
        verify = await http.post("/api/face/verify", json={"lane": "IN-1", "timeout_s": 3})
    finally:
        feeding.cancel()

    assert enroll.status_code == 200 and enroll.json() == {"templates": 5}
    assert (verify.json()["reason"], verify.json()["crew"]["code"]) == ("MATCH", "AMT-002")
    cameras = (await http.get("/api/face/cameras")).json()
    assert cameras == [{"lane": "IN-1", "on": True, "tablet": True}]


async def test_tablet_frames_are_refused_when_bad_too_large_or_switched_off(
    tablet_api: tuple[httpx.AsyncClient, TabletSource],
) -> None:
    http, tablet = tablet_api
    url = "/api/cameras/IN-1/face-frame"

    garbage = await http.post(url, content=b"not an image")
    large = await http.post(url, content=b"\0" * (face_api.MAX_FRAME_BYTES + 1))
    await http.put("/api/face/cameras/IN-1", json={"on": False})
    off = await http.post(url, content=_png(textured(tag=FACE)))
    unknown = await http.post("/api/cameras/XX-9/face-frame", content=_png(textured(tag=FACE)))

    assert (garbage.status_code, garbage.json()["detail"]["reason"]) == (422, "BAD_IMAGE")
    assert (large.status_code, large.json()["detail"]["reason"]) == (413, "PHOTO_TOO_LARGE")
    assert (off.status_code, off.json()["detail"]["reason"]) == (409, "CAMERA_OFF")
    assert unknown.status_code == 404 and tablet.latest() is None


async def test_only_a_tablet_camera_takes_frames(api: Api) -> None:
    r = await api.http.post("/api/cameras/IN-1/face-frame", content=_png(textured(tag=FACE)))

    assert (r.status_code, r.json()["detail"]["reason"]) == (409, "NOT_TABLET_CAMERA")

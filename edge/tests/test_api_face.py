"""Face enrollment and face test over the edge API: real DB (seeded), scripted face models and a
scripted camera, so every outcome is deterministic."""

import asyncio
import io
import logging
import time
import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

import cv2
import httpx
import numpy as np
import pytest
from helpers import ListSource, Scripted, shaken, textured
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from test_outbox import sent

from spbe_edge.api import face as face_api
from spbe_edge.api.app import create_app
from spbe_edge.api.deps import Services
from spbe_edge.api.stream import jpeg
from spbe_edge.config import EvidenceConfig, load_config
from spbe_edge.db import models as m
from spbe_edge.devices.base import Image
from spbe_edge.devices.camera import CameraRegistry, CaptureSource
from spbe_edge.devices.pushed_source import PushedSource
from spbe_edge.vision.face.crypto import decrypt_template, encrypt_template
from spbe_edge.vision.face.preview import FaceSeen

CFG = load_config(Path(__file__).parents[1] / "config.example.yaml")
A, B = (1.0, 0.0, 0.0), (0.0, 1.0, 0.0)
FACE, NO_FACE, LOW_LIVE, TWO_FACES, STRANGER = 1, 2, 3, 4, 5  # frame tags (scripted models)
SCRIPT = {
    FACE: (1, A, 0.95),
    NO_FACE: (0, A, 0.95),
    LOW_LIVE: (1, A, 0.55),
    TWO_FACES: (2, A, 0.95),
    STRANGER: (1, B, 0.95),
}
Sessions = async_sessionmaker[AsyncSession]


def frames(tag: int, n: int) -> list[Image]:
    return [textured(tag=tag, seed=i) for i in range(n)]


@dataclass
class Api:
    http: httpx.AsyncClient
    camera: ListSource
    db: Sessions
    svc: Services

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
async def api(
    db: Sessions, face_key: bytes, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> AsyncIterator[Api]:
    monkeypatch.setattr(face_api, "CAPTURE_GAP_S", 0.0)
    monkeypatch.setattr(face_api, "CAPTURE_TIMEOUT_S", 0.5)
    camera = ListSource([])
    services = Services(
        cfg=CFG.model_copy(update={"evidence": EvidenceConfig(dir=str(tmp_path))}),
        sessions=db,
        face=Scripted(SCRIPT).engine(),
        cameras=CameraRegistry(lambda _cfg: camera),
        face_key=face_key,
    )
    app = create_app(services)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://edge"
    ) as http:
        yield Api(http, camera, db, services)


async def test_lists_crews_with_consent_and_enrolled_templates(api: Api) -> None:
    r = await api.http.get("/api/v1/crews")

    assert r.status_code == 200
    crews = {c["code"]: c for c in r.json()}
    assert set(crews) == {"AMT-001", "AMT-002", "DRV-001", "DRV-002"}
    assert crews["AMT-001"]["consent"] is True
    assert crews["AMT-001"]["company_code"] == "TRP-001"
    assert datetime.fromisoformat(crews["AMT-001"]["created_at"]).tzinfo is not None
    assert crews["AMT-001"]["templates"] == 0  # seed templates are for sface, not the active model


async def test_new_crew_gets_the_next_code_of_its_role(api: Api) -> None:
    body = {"name": "Andi Saputra", "role": "AMT", "company_code": "TRP-001", "consent": True}

    r = await api.http.post("/api/v1/crews", json=body)

    assert r.status_code == 201
    assert (r.json()["code"], r.json()["consent"], r.json()["templates"]) == ("AMT-003", True, 0)


@pytest.mark.parametrize(
    ("role", "company"), [("DRIVER", "TRP-001"), ("AMT", "AGT-001"), ("AMT", "XXX-999")]
)
async def test_crew_must_belong_to_a_company_that_fits_its_role(
    api: Api, role: str, company: str
) -> None:
    body = {"name": "Andi Saputra", "role": role, "company_code": company, "consent": True}

    assert (await api.http.post("/api/v1/crews", json=body)).status_code == 422


async def test_deleting_a_crew_removes_it_and_its_face_data(api: Api) -> None:
    crew_id = await api.crew_id("AMT-001")
    api.camera.play(frames(FACE, 6))
    assert (await api.http.post(f"/api/v1/crews/{crew_id}/enroll")).status_code == 200

    r = await api.http.delete(f"/api/v1/crews/{crew_id}")

    assert r.status_code == 204
    assert "AMT-001" not in {c["code"] for c in (await api.http.get("/api/v1/crews")).json()}
    assert await api.templates(crew_id) == []
    assert (await api.http.delete(f"/api/v1/crews/{crew_id}")).status_code == 404


async def test_a_deleted_crew_is_not_recognized(api: Api) -> None:
    crew_id = await api.crew_id("AMT-001")
    api.camera.play(frames(FACE, 6))
    assert (await api.http.post(f"/api/v1/crews/{crew_id}/enroll")).status_code == 200
    async with api.db() as s, s.begin():  # deleted elsewhere (central sync): templates still there
        crew = await s.get(m.Crew, crew_id)
        assert crew is not None
        crew.deleted_at = datetime.now(UTC)

    r = await api.http.post("/api/v1/face/verify", json={"timeout_s": 0.3})

    assert r.status_code == 409
    assert r.json()["detail"]["reason"] == "NO_ENROLLED_FACE"


@pytest.mark.parametrize(
    ("during_capture", "status"),
    [("DELETE /api/v1/crews/{id}", 404), ("PUT /api/v1/crews/{id}/consent", 409)],
)
async def test_no_templates_for_a_crew_deleted_or_unconsented_during_the_capture(
    api: Api, monkeypatch: pytest.MonkeyPatch, during_capture: str, status: int
) -> None:
    monkeypatch.setattr(face_api, "CAPTURE_GAP_S", 0.1)  # the capture now takes ~0.5 s
    monkeypatch.setattr(face_api, "CAPTURE_TIMEOUT_S", 5.0)
    crew_id = await api.crew_id("AMT-001")
    api.camera.play(frames(FACE, 6))
    method, path = during_capture.replace("{id}", str(crew_id)).split()

    enroll = asyncio.create_task(api.http.post(f"/api/v1/crews/{crew_id}/enroll"))
    await asyncio.sleep(0.15)
    assert (await api.http.request(method, path, json={"consent": False})).is_success
    r = await enroll

    assert r.status_code == status
    assert await api.templates(crew_id) == []


async def test_enroll_refuses_a_crew_without_biometric_consent(api: Api) -> None:
    body = {"name": "Tanpa Izin", "role": "DRIVER", "company_code": "AGT-001", "consent": False}
    crew = (await api.http.post("/api/v1/crews", json=body)).json()
    api.camera.play(frames(FACE, 6))

    r = await api.http.post(f"/api/v1/crews/{crew['id']}/enroll")

    assert r.status_code == 409
    assert await api.templates(uuid.UUID(crew["id"])) == []


async def test_enroll_from_camera_replaces_all_templates_with_encrypted_ones(
    api: Api, face_key: bytes
) -> None:
    crew_id = await api.crew_id("AMT-001")
    api.camera.play(frames(FACE, 6))

    r = await api.http.post(f"/api/v1/crews/{crew_id}/enroll")

    assert r.status_code == 200 and r.json() == {"templates": 5}
    templates = await api.templates(crew_id)
    assert len(templates) == 5 and {t.model_name for t in templates} == {"scripted"}
    vector = np.frombuffer(
        decrypt_template(templates[0].embedding_enc, face_key, crew_id), np.float32
    )
    np.testing.assert_allclose(vector, A)


REGISTER = {"name": "Andi Saputra", "role": "AMT", "company_code": "TRP-001", "consent": True}


FACE_KEYS = {"face", "face_token", "embedding", "templates", "license_no", "consent"}


async def test_crew_writes_go_up_without_face_or_licence(api: Api) -> None:
    """Migration 0028: a crew goes up by name; its face and licence stay on the PC (UU PDP)."""
    crew = (await api.http.post("/api/v1/crews", json=REGISTER)).json()
    crew_id = uuid.UUID(crew["id"])
    await api.http.put(f"/api/v1/crews/{crew_id}/consent", json={"consent": False})
    await api.http.delete(f"/api/v1/crews/{crew_id}")

    async with api.db() as s:
        rows = await sent(s, "crews", crew_id)
    assert rows and rows[0].payload["name"] == "Andi Saputra"
    assert all(FACE_KEYS.isdisjoint(r.payload) for r in rows)
    assert rows[-1].payload["deleted_at"] is not None


async def test_consent_withdrawn_goes_out_without_face_data(api: Api) -> None:
    crew_id = await api.crew_id("AMT-001")
    api.camera.play(frames(FACE, 6))
    assert (await api.http.post(f"/api/v1/crews/{crew_id}/enroll")).status_code == 200

    r = await api.http.put(f"/api/v1/crews/{crew_id}/consent", json={"consent": False})

    assert r.status_code == 200
    assert await api.templates(crew_id) == []
    async with api.db() as s:
        rows = await sent(s, "crews", crew_id)
    assert all(FACE_KEYS.isdisjoint(r.payload) for r in rows)  # no face data leaves the PC


async def test_crew_name_refuses_unsafe_text(api: Api) -> None:
    r = await api.http.post("/api/v1/crews", json=REGISTER | {"name": "Budi & Sons"})

    assert (r.status_code, r.json()["detail"]) == (422, {"reason": "UNSAFE_TEXT"})
    async with api.db() as s:
        assert await s.scalar(select(m.Crew).where(m.Crew.name == "Budi & Sons")) is None


async def test_register_takes_the_face_first_then_saves_it_with_the_new_crew(
    api: Api, face_key: bytes
) -> None:
    api.camera.play(frames(FACE, 6))

    draft = await api.http.post("/api/v1/face/drafts?lane=IN-1", json={"consent": True})
    crews_before = await api.http.get("/api/v1/crews")
    body = REGISTER | {"face_token": draft.json()["token"]}
    created = await api.http.post("/api/v1/crews", json=body)
    again = await api.http.post("/api/v1/crews", json=body)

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

    r = await api.http.post("/api/v1/face/drafts?lane=IN-1", json={"consent": False})

    assert (r.status_code, r.json()["detail"]["reason"]) == (409, "NO_CONSENT")


async def _enrolled(api: Api, code: str) -> uuid.UUID:
    crew_id = await api.crew_id(code)
    api.camera.play(frames(FACE, 6))
    assert (await api.http.post(f"/api/v1/crews/{crew_id}/enroll")).status_code == 200
    return crew_id


@pytest.mark.parametrize("status", ["ACTIVE", "INACTIVE"])
async def test_a_registered_face_is_refused_naming_its_crew(api: Api, status: str) -> None:
    crew_id = await _enrolled(api, "AMT-001")
    async with api.db() as s, s.begin():  # a switched-off crew must not come back under a new name
        await s.execute(update(m.Crew).where(m.Crew.id == crew_id).values(status=status))
    crew = next(c for c in (await api.http.get("/api/v1/crews")).json() if c["code"] == "AMT-001")
    api.camera.play(frames(FACE, 6))

    r = await api.http.post("/api/v1/face/drafts?lane=IN-1", json={"consent": True})

    assert r.status_code == 409
    assert r.json()["detail"] == {
        "reason": "FACE_TAKEN",
        "name": crew["name"],
        "code": "AMT-001",
        "company": crew["company_name"],
    }


async def test_two_captures_of_one_face_make_one_crew(api: Api) -> None:
    drafts = []
    for _ in range(2):  # both taken before either is saved
        api.camera.play(frames(FACE, 6))
        r = await api.http.post("/api/v1/face/drafts?lane=IN-1", json={"consent": True})
        drafts.append(r.json()["token"])

    first = await api.http.post("/api/v1/crews", json=REGISTER | {"face_token": drafts[0]})
    second = await api.http.post("/api/v1/crews", json=REGISTER | {"face_token": drafts[1]})

    assert first.status_code == 201
    assert (second.status_code, second.json()["detail"]["reason"]) == (409, "FACE_TAKEN")
    assert len((await api.http.get("/api/v1/crews")).json()) == 5  # the four seeded and the first


async def test_two_tablets_saving_one_face_at_once_make_one_crew(api: Api) -> None:
    drafts = []
    for _ in range(2):
        api.camera.play(frames(FACE, 6))
        r = await api.http.post("/api/v1/face/drafts?lane=IN-1", json={"consent": True})
        drafts.append(r.json()["token"])

    saved = await asyncio.gather(
        *(api.http.post("/api/v1/crews", json=REGISTER | {"face_token": d}) for d in drafts)
    )

    assert sorted(r.status_code for r in saved) == [201, 409]


async def test_enrolling_again_is_for_the_crews_own_face_only(api: Api) -> None:
    own = await _enrolled(api, "AMT-001")
    api.camera.play(frames(FACE, 6))
    again = await api.http.post(f"/api/v1/crews/{own}/enroll")
    other = await api.crew_id("AMT-002")
    before = len(await api.templates(other))
    api.camera.play(frames(FACE, 6))
    taken = await api.http.post(f"/api/v1/crews/{other}/enroll")

    assert again.status_code == 200
    assert (taken.status_code, taken.json()["detail"]["code"]) == (409, "AMT-001")
    assert len(await api.templates(other)) == before  # what it had stays


async def test_a_rejected_form_keeps_the_captured_face(api: Api) -> None:
    api.camera.play(frames(FACE, 6))
    draft = await api.http.post("/api/v1/face/drafts?lane=IN-1", json={"consent": True})
    body = REGISTER | {"face_token": draft.json()["token"]}

    wrong = await api.http.post("/api/v1/crews", json=body | {"company_code": "AGT-001"})  # agent
    no_consent = await api.http.post("/api/v1/crews", json=body | {"consent": False})
    fixed = await api.http.post("/api/v1/crews", json=body)

    assert wrong.json()["detail"]["reason"] == "COMPANY_ROLE_MISMATCH"
    assert (no_consent.status_code, no_consent.json()["detail"]["reason"]) == (409, "NO_CONSENT")
    assert fixed.status_code == 201 and fixed.json()["templates"] == 5


async def test_enroll_says_why_the_camera_never_gave_a_good_photo(api: Api) -> None:
    crew_id = await api.crew_id("AMT-001")
    api.camera.play(frames(NO_FACE, 6))

    r = await api.http.post(f"/api/v1/crews/{crew_id}/enroll")

    assert r.status_code == 422 and r.json()["detail"]["reason"] == "NO_FACE"
    assert len(await api.templates(crew_id)) == 2  # the old templates stay


async def test_enroll_failure_names_the_face_problem_with_counts_and_best_scores(
    api: Api,
) -> None:
    crew_id = await api.crew_id("AMT-001")
    api.camera.play(frames(LOW_LIVE, 4) + frames(NO_FACE, 1))  # a face, never live enough

    r = await api.http.post(f"/api/v1/crews/{crew_id}/enroll")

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

    r = await api.http.post(f"/api/v1/crews/{crew_id}/enroll", files=files)

    assert r.status_code == 200 and r.json() == {"templates": 3}


async def test_someone_behind_the_crew_only_delays_the_photos(api: Api) -> None:
    crew_id = await api.crew_id("AMT-001")
    api.camera.play(frames(FACE, 2) + frames(TWO_FACES, 3) + frames(FACE, 4))

    r = await api.http.post(f"/api/v1/crews/{crew_id}/enroll")

    assert r.status_code == 200 and r.json() == {"templates": 5}


@pytest.mark.parametrize("odd_at", [0, 2, 4])
async def test_one_odd_photo_is_taken_again_not_the_whole_registration(
    api: Api, face_key: bytes, odd_at: int
) -> None:
    crew_id = await api.crew_id("AMT-001")
    api.camera.play(frames(FACE, odd_at) + frames(STRANGER, 1) + frames(FACE, 6))

    r = await api.http.post(f"/api/v1/crews/{crew_id}/enroll")

    assert r.status_code == 200 and r.json() == {"templates": 5}
    for t in await api.templates(crew_id):  # the odd one is in none of them
        vector = np.frombuffer(decrypt_template(t.embedding_enc, face_key, crew_id), np.float32)
        np.testing.assert_allclose(vector, A)


@pytest.mark.parametrize("first", [2, 3, 4])
async def test_another_person_taking_over_the_capture_is_refused(api: Api, first: int) -> None:
    crew_id = await api.crew_id("AMT-001")
    api.camera.play(frames(FACE, first) + frames(STRANGER, 8))

    r = await api.http.post(f"/api/v1/crews/{crew_id}/enroll")

    assert (r.status_code, r.json()["detail"]["reason"]) == (422, "NOT_SAME_FACE")
    assert len(await api.templates(crew_id)) == 2  # the old templates stay
    kept = (await api.http.get("/api/v1/face-failures")).json()
    assert [(k["scan"], k["reason"]) for k in kept] == [("register", "NOT_SAME_FACE")]


async def test_shaken_photos_are_waited_out(api: Api) -> None:
    crew_id = await api.crew_id("AMT-001")
    api.camera.play([shaken(FACE, seed=i) for i in range(4)] + frames(FACE, 6))
    steady = await api.http.post(f"/api/v1/crews/{crew_id}/enroll")
    api.camera.play([shaken(FACE, seed=i) for i in range(4)])
    never = await api.http.post(f"/api/v1/crews/{crew_id}/enroll")

    assert steady.status_code == 200
    detail = never.json()["detail"]
    assert (detail["reason"], detail["frames"]) == ("BLUR", {"BLUR": 4})


async def test_a_failed_capture_logs_why_it_failed(
    api: Api, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO, "spbe_edge.api.face")
    api.camera.play(frames(TWO_FACES, 3))

    r = await api.http.post("/api/v1/face/drafts?lane=IN-1", json={"consent": True})

    assert (r.status_code, r.json()["detail"]["reason"]) == (422, "MULTIPLE_FACES")
    assert "face registration lane='IN-1' refused {'reason': 'MULTIPLE_FACES'" in caplog.text


async def test_a_captured_and_a_registered_face_are_logged_without_naming_anyone(
    api: Api, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO, "spbe_edge.api.face")
    api.camera.play(frames(FACE, 6))
    draft = await api.http.post("/api/v1/face/drafts?lane=IN-1", json={"consent": True})
    body = REGISTER | {"face_token": draft.json()["token"]}
    assert (await api.http.post("/api/v1/crews", json=body)).status_code == 201

    api.camera.play(frames(FACE, 6))
    taken = await api.http.post("/api/v1/face/drafts?lane=IN-1", json={"consent": True})

    assert taken.json()["detail"]["reason"] == "FACE_TAKEN"
    lines = [r.getMessage() for r in caplog.records if r.name == "spbe_edge.api.face"]
    assert [line.split(" took=")[0] for line in lines] == [
        "face registration lane='IN-1' captured",
        "face registration lane='IN-1' captured",
        "face registration refused reason=FACE_TAKEN",
    ]


async def test_every_failed_scan_leaves_one_picture_and_its_reason(api: Api) -> None:
    async def kept() -> list[tuple[str, str, str | None]]:
        rows = (await api.http.get("/api/v1/face-failures")).json()
        return [(r["scan"], r["reason"], r["hint"]) for r in rows]

    api.camera.play(frames(LOW_LIVE, 3))
    draft = "/api/v1/face/drafts?lane=IN-1"
    assert (await api.http.post(draft, json={"consent": True})).status_code == 422
    api.camera.play(frames(FACE, 6))
    token = (await api.http.post(draft, json={"consent": True})).json()["token"]
    assert await kept() == [("register", "NOT_LIVE", None)]  # a good scan leaves none
    saved = await api.http.post("/api/v1/crews", json=REGISTER | {"face_token": token})
    assert saved.status_code == 201
    api.camera.play(frames(FACE, 6))
    assert (await api.http.post(draft, json={"consent": True})).status_code == 409
    api.camera.play(frames(NO_FACE, 3))
    await api.http.post("/api/v1/face/verify", json={"timeout_s": 0.3})

    assert await kept() == [
        ("test", "NO_FACE", "NO_FACE"),
        ("register", "FACE_TAKEN", None),
        ("register", "NOT_LIVE", None),
    ]
    newest = (await api.http.get("/api/v1/face-failures")).json()[0]["id"]
    photo = await api.http.get(f"/api/v1/face-failures/{newest}.jpg")
    assert photo.content[:2] == b"\xff\xd8" and photo.headers["cache-control"] == "no-store"
    other = await api.http.get("/api/v1/face-failures/anything.jpg")
    assert (other.status_code, other.json()["detail"]["reason"]) == (404, "NO_PHOTO")


async def test_the_tablet_follows_the_capture_one_at_a_time_per_lane(
    api: Api, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(face_api, "CAPTURE_GAP_S", 0.1)  # the frontal photos now take ~0.4 s
    monkeypatch.setattr(face_api, "CAPTURE_TIMEOUT_S", 5.0)
    api.camera.play(frames(FACE, 6))
    progress, draft = "/api/v1/face/cameras/IN-1/capture", "/api/v1/face/drafts?lane=IN-1"

    before = await api.http.get(progress)
    capture = asyncio.create_task(api.http.post(draft, json={"consent": True}))
    await asyncio.sleep(0.15)
    during = (await api.http.get(progress)).json()
    second = await api.http.post(draft, json={"consent": True})
    done = await capture
    after = await api.http.get(progress)

    assert before.json() is None and after.json() is None
    assert during["needed"] == 5
    assert 1 <= during["photos"] < 5 and during["hint"] is None
    assert (second.status_code, second.json()["detail"]["reason"]) == (409, "CAPTURE_BUSY")
    assert done.status_code == 201


async def test_face_test_recognizes_the_enrolled_crew(api: Api) -> None:
    crew_id = await api.crew_id("AMT-002")
    api.camera.play(frames(FACE, 6))
    assert (await api.http.post(f"/api/v1/crews/{crew_id}/enroll")).status_code == 200
    api.camera.play(frames(FACE, 8))

    r = await api.http.post("/api/v1/face/verify", json={"timeout_s": 3})

    assert r.status_code == 200
    assert (r.json()["reason"], r.json()["crew"]["code"]) == ("MATCH", "AMT-002")
    assert r.json()["score"] > 0.99 and r.json()["live_score"] == 0.95


async def test_face_test_without_any_enrolled_face_is_refused(api: Api) -> None:
    api.camera.play(frames(FACE, 8))

    r = await api.http.post("/api/v1/face/verify", json={"timeout_s": 1})

    assert r.status_code == 409  # seed templates belong to another model (sface), not "scripted"


async def test_deleting_the_face_removes_every_template(api: Api) -> None:
    crew_id = await api.crew_id("AMT-001")

    r = await api.http.delete(f"/api/v1/crews/{crew_id}/face")

    assert r.status_code == 204 and await api.templates(crew_id) == []


async def test_withdrawing_consent_also_deletes_the_face(api: Api) -> None:
    crew_id = await api.crew_id("AMT-001")

    r = await api.http.put(f"/api/v1/crews/{crew_id}/consent", json={"consent": False})

    assert r.status_code == 200
    assert (r.json()["consent"], r.json()["templates"]) == (False, 0)
    assert await api.templates(crew_id) == []


async def test_unknown_crew_is_404(api: Api) -> None:
    assert (await api.http.post(f"/api/v1/crews/{uuid.uuid4()}/enroll")).status_code == 404


async def test_face_cameras_and_health(api: Api) -> None:
    api.camera.play(frames(FACE, 1))

    cameras = await api.http.get("/api/v1/face/cameras")
    health = await api.http.get("/api/v1/health")

    assert cameras.json() == [
        {"lane": "IN-1", "on": True, "tablet": False}
    ]  # OUT-1 has no face camera
    body = health.json()
    outbox = body.pop("outbox")
    last_ok = body.pop("last_ok")
    assert last_ok["db"] and last_ok["cameras"]["IN-1"] == last_ok["db"]  # both seen up just now
    assert (last_ok["io"], last_ok["rfid"], last_ok["anpr"]) == ({}, {}, {})
    expected = {  # no lanes yet, no reader or plate camera set
        "status": "ok", "db": True, "cameras": {"IN-1": True}, "io": {}, "rfid": {}, "anpr": {},
        "pemeliharaan": False, "versi": None,  # no update hold; a dev checkout has no .versi
    }  # fmt: skip
    assert body == expected
    assert outbox["pending"] > 0 and 0 <= outbox["oldest_age_s"] < 60  # the seed, just written


async def test_health_tells_what_waits_for_the_cloud(api: Api) -> None:
    async with api.db() as s, s.begin():
        await s.execute(update(m.Outbox).values(created_at=func.now() - timedelta(minutes=7)))
        await s.execute(update(m.Outbox).where(m.Outbox.seq % 2 == 0).values(sent_at=func.now()))
        unsent = await s.scalar(select(func.count()).where(m.Outbox.sent_at.is_(None)))
    aged = (await api.http.get("/api/v1/health")).json()["outbox"]

    async with api.db() as s, s.begin():
        await s.execute(update(m.Outbox).values(sent_at=func.now()))
    drained = (await api.http.get("/api/v1/health")).json()["outbox"]

    async with api.db() as s, s.begin():
        await s.execute(update(m.Site).values(deleted_at=func.now()))
    not_activated = (await api.http.get("/api/v1/health")).json()["outbox"]

    assert aged["pending"] == unsent and 420 <= aged["oldest_age_s"] < 480
    assert drained == {"pending": 0, "oldest_age_s": None}
    assert not_activated is None  # no site: nothing is sent, no Cloud light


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
    health = await webcam_api.http.get("/api/v1/health")
    await asyncio.sleep(0.2)  # had health read a frame, the grab thread would be opening it

    assert health.json()["cameras"] == {"IN-1": True}  # no failed open: ready
    assert webcam_api.opened == []  # every page polls health: it must not keep the light on


async def test_a_switched_off_face_camera_refuses_face_test_and_enrollment(
    webcam_api: WebcamApi, db: Sessions
) -> None:
    http = webcam_api.http
    async with db() as s:
        crew_id = await s.scalar(select(m.Crew.id).where(m.Crew.code == "AMT-001"))  # consented

    off = await http.put("/api/v1/face/cameras/IN-1", json={"on": False})
    listed = await http.get("/api/v1/face/cameras")
    test = await http.post("/api/v1/face/verify", json={"lane": "IN-1"})
    enroll = await http.post(f"/api/v1/crews/{crew_id}/enroll?lane=IN-1")
    on = await http.put("/api/v1/face/cameras/IN-1", json={"on": True})

    assert off.json() == {"lane": "IN-1", "on": False, "tablet": False} and listed.json() == [
        off.json()
    ]
    for r in (test, enroll):  # at once, not after waiting 15-20 s for a face
        assert (r.status_code, r.json()["detail"]["reason"]) == (409, "CAMERA_OFF")
    assert on.json() == {"lane": "IN-1", "on": True, "tablet": False} and webcam_api.webcam.on


async def test_only_a_real_camera_can_be_switched(api: Api) -> None:
    r = await api.http.put("/api/v1/face/cameras/IN-1", json={"on": False})  # a scripted source
    unknown = await api.http.put("/api/v1/face/cameras/XX-9", json={"on": False})

    assert (r.status_code, r.json()["detail"]["reason"]) == (409, "CAMERA_NOT_SWITCHABLE")
    assert unknown.status_code == 404


async def test_preview_stream_sends_the_picture_as_is_and_its_face_to_the_tablet() -> None:
    frame = frames(FACE, 1)[0]
    seen: list[FaceSeen] = []
    stream = face_api.mjpeg(ListSource([frame]), Scripted(SCRIPT).engine(), CFG.face, seen.append)

    parts = [await anext(stream) for _ in range(30) if not seen]

    shown = jpeg(frame, CFG.preview.max_width, CFG.preview.quality)
    assert all(p.endswith(shown + b"\r\n") for p in parts)  # nothing drawn over the face
    assert seen and seen[0].box is not None


async def test_the_crews_own_view_is_not_analysed() -> None:
    stream = face_api.mjpeg(ListSource(frames(FACE, 1)), Scripted(SCRIPT).engine(), CFG.face)

    part = await anext(stream)

    assert part.startswith(b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: ")
    assert part.split(b"\r\n\r\n", 1)[1].startswith(b"\xff\xd8")


async def test_the_lane_face_is_the_open_previews_latest_and_null_once_it_closed(api: Api) -> None:
    face = FaceSeen(box=(0.1, 0.2, 0.3, 0.4), ratio=1.6, ok=True, reason=None)

    before = await api.http.get("/api/v1/cameras/IN-1/face")
    api.svc.seen["IN-1"] = (time.monotonic(), face)
    now = await api.http.get("/api/v1/cameras/IN-1/face")
    api.svc.seen["IN-1"] = (time.monotonic() - face_api.SEEN_TTL_S, face)  # the preview closed
    closed = await api.http.get("/api/v1/cameras/IN-1/face")
    unknown = await api.http.get("/api/v1/cameras/XX-9/face")

    assert (before.status_code, before.json()) == (200, None)
    assert now.json() == {"box": [0.1, 0.2, 0.3, 0.4], "ratio": 1.6, "ok": True, "reason": None}
    assert closed.json() is None and unknown.status_code == 404


@pytest.fixture
async def tablet_api(
    db: Sessions, face_key: bytes, monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[httpx.AsyncClient]:
    """The API over a real PushedSource, fed through POST /cameras/{lane}/frame."""
    monkeypatch.setattr(face_api, "CAPTURE_GAP_S", 0.0)
    tablet = PushedSource()
    services = Services(
        cfg=CFG,
        sessions=db,
        face=Scripted(SCRIPT).engine(),
        cameras=CameraRegistry(lambda _cfg: tablet),
        face_key=face_key,
    )
    transport = httpx.ASGITransport(app=create_app(services))
    async with httpx.AsyncClient(transport=transport, base_url="http://edge") as http:
        yield http


async def test_frames_from_the_tablet_feed_the_face_check(
    tablet_api: httpx.AsyncClient, db: Sessions, face_key: bytes
) -> None:
    http = tablet_api
    url = "/api/v1/cameras/IN-1/frame?device=tablet-0001&seen=false"
    async with db() as s:  # AMT-002 enrolled (the guided enrollment has its own tests)
        crew_id = await s.scalar(select(m.Crew.id).where(m.Crew.code == "AMT-002"))
        assert crew_id is not None
        vector = np.asarray(A, np.float32).tobytes()
        s.add(
            m.FaceTemplate(
                crew_id=crew_id,
                model_name="scripted",
                embedding_enc=encrypt_template(vector, face_key, crew_id),
            )
        )
        await s.commit()

    sending = asyncio.Event()

    async def feed() -> None:  # the tablet sends frames while its face view is open
        for i in range(200):
            frame = bytes(cv2.imencode(".png", textured(tag=FACE, seed=i))[1])  # lossless
            r = await http.post(url, content=frame)
            assert r.status_code == 204
            sending.set()
            await asyncio.sleep(0.01)

    feeding = asyncio.create_task(feed())
    try:
        await sending.wait()  # the camera is on once the tablet's first frame is in
        verify = await http.post("/api/v1/face/verify", json={"lane": "IN-1", "timeout_s": 3})
        cameras = (await http.get("/api/v1/face/cameras")).json()
    finally:
        feeding.cancel()

    assert (verify.json()["reason"], verify.json()["crew"]["code"]) == ("MATCH", "AMT-002")
    assert cameras == [{"lane": "IN-1", "on": True, "tablet": True}]

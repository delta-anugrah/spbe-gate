"""Face enrollment and face test for the tablet (SPEC-EDGE §6.4, §7 /crews/{id}/enroll).

Faces are stored only as encrypted embeddings (crew id bound as AAD). Photos stay in memory just
long enough to be embedded, and nothing about a face is logged. Responses carry English reason
codes; the tablet turns them into Indonesian text."""

import asyncio
import time
import uuid
from collections import Counter
from collections.abc import AsyncIterator, Sequence
from datetime import UTC, datetime
from functools import partial
from typing import Annotated, Literal

import cv2
import numpy as np
from fastapi import APIRouter, File, HTTPException, Request, Response, UploadFile, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from spbe_edge.api import stream
from spbe_edge.api.deps import Services, Svc
from spbe_edge.config import CameraConfig, FaceConfig
from spbe_edge.db.models import Company, Crew, FaceTemplate
from spbe_edge.devices.base import FrameSource, Image
from spbe_edge.devices.camera import CaptureSource
from spbe_edge.devices.tablet import TabletSource
from spbe_edge.text import aman
from spbe_edge.vision.face.base import Embedding, FaceEngine
from spbe_edge.vision.face.crypto import encrypt_template
from spbe_edge.vision.face.enroll import EnrollError, Template, enroll
from spbe_edge.vision.face.templates import TemplateKeyMismatch, load_templates
from spbe_edge.vision.face.verifier import FrameAnalysis, analyze_frame, verify

router = APIRouter()
CAPTURE_COUNT = 5
CAPTURE_GAP_S = 0.4  # spread the enrollment photos over a couple of seconds
CAPTURE_TIMEOUT_S = 20.0
MAX_UPLOAD_BYTES = 10 * 1024 * 1024
MAX_FRAME_BYTES = 1024 * 1024  # a 640 px JPEG from the tablet is about 50 KB
SWITCHABLE = (CaptureSource, TabletSource)
CODE_PREFIX = {"AMT": "AMT", "DRIVER": "DRV"}
COMPANY_KIND = {"AMT": "TRANSPORTER", "DRIVER": "AGENT"}


class CrewOut(BaseModel):
    id: uuid.UUID
    code: str
    name: str
    role: str
    company_code: str
    company_name: str
    consent: bool
    templates: int  # usable by the active face model


class CrewIn(BaseModel):
    name: str = Field(min_length=3, max_length=100)
    role: Literal["AMT", "DRIVER"]
    company_code: str
    consent: bool
    face_token: str | None = None  # POST /face/drafts: the face captured first, saved with it


class ConsentIn(BaseModel):
    consent: bool


class EnrollOut(BaseModel):
    templates: int


class FaceDraftIn(BaseModel):
    consent: bool  # asked before the face is taken (UU PDP)


class FaceDraftOut(BaseModel):
    token: str  # for POST /crews, once, within drafts.TTL_S
    templates: int


class VerifyIn(BaseModel):
    lane: str | None = None
    crew_ids: list[uuid.UUID] | None = None  # default: everyone with an enrolled face
    timeout_s: float | None = Field(default=None, gt=0, le=60)


class VerifyOut(BaseModel):
    reason: str
    crew: CrewOut | None
    score: float
    live_score: float
    frames_used: int


class FaceCameraOut(BaseModel):
    lane: str
    on: bool  # False: switched off on the tablet, the camera stays closed
    tablet: bool  # driver tablet: the tablet's own camera, which the tablet itself feeds


class FaceCameraIn(BaseModel):
    on: bool


def _problem(code: int, reason: str, **extra: object) -> HTTPException:
    return HTTPException(code, {"reason": reason, **extra})


async def _crews(
    s: AsyncSession, model_name: str, ids: Sequence[uuid.UUID] | None = None
) -> list[CrewOut]:
    counts = (
        select(FaceTemplate.crew_id, func.count().label("n"))
        .where(FaceTemplate.model_name == model_name, FaceTemplate.deleted_at.is_(None))
        .group_by(FaceTemplate.crew_id)
        .subquery()
    )
    q = (
        select(Crew, Company, func.coalesce(counts.c.n, 0))
        .join(Company, Company.id == Crew.company_id)
        .outerjoin(counts, counts.c.crew_id == Crew.id)
        .where(Crew.deleted_at.is_(None))
        .order_by(Crew.code)
    )
    if ids is not None:
        q = q.where(Crew.id.in_(ids))
    return [
        CrewOut(
            id=crew.id,
            code=crew.code,
            name=crew.name,
            role=crew.role,
            company_code=company.code,
            company_name=company.name,
            consent=crew.consent_at is not None,
            templates=n,
        )
        for crew, company, n in (await s.execute(q)).all()
    ]


async def _crew(s: AsyncSession, crew_id: uuid.UUID, lock: bool = False) -> Crew:
    crew = await s.get(Crew, crew_id, with_for_update=True if lock else None)
    if crew is None or crew.deleted_at is not None:
        raise _problem(404, "CREW_NOT_FOUND")
    return crew


async def _next_code(s: AsyncSession, role: str) -> str:
    prefix = CODE_PREFIX[role]
    codes = await s.scalars(select(Crew.code).where(Crew.code.like(f"{prefix}-%")))
    numbers = [int(n) for c in codes if (n := c.rsplit("-", 1)[1]).isdigit()]
    return f"{prefix}-{max(numbers, default=0) + 1:03d}"


def _face_camera(svc: Services, lane: str | None) -> tuple[str, CameraConfig]:
    for cfg in svc.cfg.lanes:
        if cfg.face_camera is not None and lane in (None, cfg.id):
            return cfg.id, cfg.face_camera
    raise _problem(404, "NO_FACE_CAMERA", lane=lane)


def _source(svc: Services, camera: CameraConfig) -> FrameSource:
    """The camera to read faces from; 409 while it is switched off (no wait for a timeout)."""
    source = svc.cameras.get(camera)
    if isinstance(source, SWITCHABLE) and not source.on:
        raise _problem(409, "CAMERA_OFF")
    return source


async def _capture(svc: Services, camera: CameraConfig) -> list[Image]:
    """CAPTURE_COUNT frames that pass the quality gate and liveness, CAPTURE_GAP_S apart. On a
    timeout the 422 names the most common problem of the faces seen, with the count of frames per
    reason and the best liveness/sharpness reached (numbers only, no image)."""
    source, cfg = _source(svc, camera), svc.cfg.face
    loop = asyncio.get_running_loop()
    photos: list[Image] = []
    seen: Counter[str] = Counter()
    best_live = best_blur = 0.0
    last_ts = None
    deadline = time.monotonic() + CAPTURE_TIMEOUT_S
    while len(photos) < CAPTURE_COUNT and time.monotonic() < deadline:
        latest = source.latest()
        if latest is None or latest[1] == last_ts:
            await asyncio.sleep(0.05)
            continue
        img, last_ts = latest
        a = await loop.run_in_executor(None, analyze_frame, img, {}, cfg, svc.face)
        if a.valid and a.live >= cfg.live_threshold:
            photos.append(img)
            await asyncio.sleep(CAPTURE_GAP_S)
            continue
        if a.quality is not None:
            best_blur = max(best_blur, a.quality.blur)
        if a.valid:
            best_live = max(best_live, a.live)
        seen["NO_FACE" if a.quality is None else a.quality.reason or "NOT_LIVE"] += 1
    if len(photos) < CAPTURE_COUNT:
        faces = {k: n for k, n in seen.items() if k != "NO_FACE"}  # says more than an empty frame
        raise _problem(
            422,
            max(faces, key=faces.__getitem__) if faces else "NO_FACE",
            frames=dict(seen),
            best_live=round(best_live, 2),
            best_blur=round(best_blur),
        )
    return photos


async def _face_templates(
    svc: Services, lane: str | None, photos: list[UploadFile] | None = None
) -> list[Template]:
    """From uploaded photos, or else from CAPTURE_COUNT good frames of the lane's face camera."""
    try:
        if photos:
            images = [_decode(await p.read()) for p in photos]
        else:
            images = await _capture(svc, _face_camera(svc, lane)[1])
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(None, enroll, images, svc.face, svc.cfg.face)
    except EnrollError as e:
        raise _problem(422, e.reason, photo=e.photo) from e


def _add_templates(
    s: AsyncSession, svc: Services, crew_id: uuid.UUID, templates: Sequence[Template]
) -> None:
    for t in templates:
        blob = encrypt_template(t.embedding.astype(np.float32).tobytes(), svc.face_key, crew_id)
        s.add(
            FaceTemplate(
                crew_id=crew_id,
                model_name=svc.face.embedder.name,
                embedding_enc=blob,
                quality=t.quality,
            )
        )


def _decode(data: bytes) -> Image:
    if len(data) > MAX_UPLOAD_BYTES:
        raise _problem(413, "PHOTO_TOO_LARGE")
    img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        raise _problem(422, "BAD_IMAGE")
    return np.asarray(img, np.uint8)


async def _candidates(
    s: AsyncSession, svc: Services, crew_ids: Sequence[uuid.UUID] | None
) -> dict[str, list[Embedding]]:
    try:
        return await load_templates(s, svc.face.embedder.name, svc.face_key, crew_ids)
    except TemplateKeyMismatch as e:
        raise _problem(500, "TEMPLATE_KEY_MISMATCH") from e


@router.get("/crews")
async def list_crews(svc: Svc) -> list[CrewOut]:
    async with svc.sessions() as s:
        return await _crews(s, svc.face.embedder.name)


@router.post("/crews", status_code=status.HTTP_201_CREATED)
async def create_crew(body: CrewIn, svc: Svc) -> CrewOut:
    """Edge-local crew creation, for development until crews arrive from central (sync). With a
    face_token, the face captured first is saved with the crew."""
    if not aman(body.name):
        raise _problem(422, "UNSAFE_TEXT")
    token, draft = body.face_token, None
    if token is not None:
        if not body.consent:
            raise _problem(409, "NO_CONSENT")
        if (draft := svc.face_drafts.take(token)) is None:
            raise _problem(409, "FACE_DRAFT_GONE")  # past drafts.TTL_S, or saved already
    try:
        async with svc.sessions() as s, s.begin():
            company = await s.scalar(
                select(Company).where(
                    Company.code == body.company_code, Company.deleted_at.is_(None)
                )
            )
            if company is None or company.kind != COMPANY_KIND[body.role]:
                raise _problem(422, "COMPANY_ROLE_MISMATCH")
            crew = Crew(
                code=await _next_code(s, body.role),
                name=body.name.strip(),
                role=body.role,
                company_id=company.id,
                consent_at=(draft.consent_at if draft else datetime.now(UTC))
                if body.consent
                else None,
            )
            s.add(crew)
            if draft is not None:
                await s.flush()  # the crew's id: the templates' foreign key and AAD
                _add_templates(s, svc, crew.id, draft.templates)
    except BaseException:
        if token is not None and draft is not None:
            svc.face_drafts.back(token, draft)  # fix the form and save again, no new capture
        raise
    async with svc.sessions() as s:
        return (await _crews(s, svc.face.embedder.name, [crew.id]))[0]


@router.put("/crews/{crew_id}/consent")
async def set_consent(crew_id: uuid.UUID, body: ConsentIn, svc: Svc) -> CrewOut:
    async with svc.sessions() as s, s.begin():
        crew = await _crew(s, crew_id)
        if body.consent:
            crew.consent_at = crew.consent_at or datetime.now(UTC)
        else:  # UU PDP: consent withdrawn, biometric data goes
            crew.consent_at = None
            await s.execute(delete(FaceTemplate).where(FaceTemplate.crew_id == crew_id))
    async with svc.sessions() as s:
        return (await _crews(s, svc.face.embedder.name, [crew_id]))[0]


@router.post("/crews/{crew_id}/enroll")
async def enroll_face(
    crew_id: uuid.UUID,
    svc: Svc,
    lane: str | None = None,
    photos: Annotated[list[UploadFile] | None, File()] = None,
) -> EnrollOut:
    """Enroll from uploaded photos, or else from CAPTURE_COUNT good frames of the lane's face
    camera. Replaces every template the crew had."""
    async with svc.sessions() as s:
        if (await _crew(s, crew_id)).consent_at is None:
            raise _problem(409, "NO_CONSENT")
    templates = await _face_templates(svc, lane, photos)
    async with svc.sessions() as s, s.begin():
        # the capture took seconds: consent again under the row lock, which a delete waits for
        if (await _crew(s, crew_id, lock=True)).consent_at is None:
            raise _problem(409, "NO_CONSENT")
        await s.execute(delete(FaceTemplate).where(FaceTemplate.crew_id == crew_id))
        _add_templates(s, svc, crew_id, templates)
    return EnrollOut(templates=len(templates))


@router.post("/face/drafts", status_code=status.HTTP_201_CREATED)
async def capture_face_draft(body: FaceDraftIn, svc: Svc, lane: str | None = None) -> FaceDraftOut:
    """Registration, face first: capture the face of a crew not saved yet. Its embeddings wait in
    memory for POST /crews with the returned face_token."""
    if not body.consent:
        raise _problem(409, "NO_CONSENT")
    consent_at = datetime.now(UTC)
    templates = await _face_templates(svc, lane)
    return FaceDraftOut(token=svc.face_drafts.put(templates, consent_at), templates=len(templates))


@router.delete("/crews/{crew_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_crew(crew_id: uuid.UUID, svc: Svc) -> Response:
    """Edge-local, like create_crew. The row stays, marked deleted (visits keep their crew, the
    code is not handed out again); the face templates go for good (UU PDP)."""
    async with svc.sessions() as s, s.begin():
        (await _crew(s, crew_id, lock=True)).deleted_at = datetime.now(UTC)
        await s.execute(delete(FaceTemplate).where(FaceTemplate.crew_id == crew_id))
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/crews/{crew_id}/face", status_code=status.HTTP_204_NO_CONTENT)
async def delete_face(crew_id: uuid.UUID, svc: Svc) -> Response:
    async with svc.sessions() as s, s.begin():
        await _crew(s, crew_id)
        await s.execute(delete(FaceTemplate).where(FaceTemplate.crew_id == crew_id))
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def _camera_out(svc: Services, lane: str, camera: CameraConfig) -> FaceCameraOut:
    source = svc.cameras.get(camera)
    on = not isinstance(source, SWITCHABLE) or source.on
    return FaceCameraOut(lane=lane, on=on, tablet=camera.driver == "tablet")


@router.get("/face/cameras")
async def face_cameras(svc: Svc) -> list[FaceCameraOut]:
    return [
        _camera_out(svc, lane.id, lane.face_camera)
        for lane in svc.cfg.lanes
        if lane.face_camera is not None
    ]


@router.put("/face/cameras/{lane}")
async def switch_face_camera(lane: str, body: FaceCameraIn, svc: Svc) -> FaceCameraOut:
    """Off: the camera closes at once and stays closed (its light goes off). On: it opens again
    when something reads it, like the preview."""
    lane_id, camera = _face_camera(svc, lane)
    source = svc.cameras.get(camera)
    if not isinstance(source, SWITCHABLE):  # a photo folder: nothing to switch
        raise _problem(409, "CAMERA_NOT_SWITCHABLE")
    source.switch(body.on)
    return _camera_out(svc, lane_id, camera)


@router.post("/face/verify")
async def face_test(body: VerifyIn, svc: Svc) -> VerifyOut:
    """Face test against every enrolled crew (1:N), or only body.crew_ids."""
    _, camera = _face_camera(svc, body.lane)
    source = _source(svc, camera)
    async with svc.sessions() as s:
        candidates = await _candidates(s, svc, body.crew_ids)
    if not candidates:
        raise _problem(409, "NO_ENROLLED_FACE")
    deadline = time.monotonic() + (body.timeout_s or svc.cfg.timeouts.face_s)
    r = await verify(source, candidates, svc.cfg.face, deadline, svc.face)
    crew = None
    if r.crew_id is not None:
        async with svc.sessions() as s:
            crew = (await _crews(s, svc.face.embedder.name, [uuid.UUID(r.crew_id)]))[0]
    return VerifyOut(
        reason=r.reason,
        crew=crew,
        score=r.score,
        live_score=r.live_score,
        frames_used=r.frames_used,
    )


# what the crew should do, drawn over the preview (cv2.putText: ASCII only)
HINTS = {
    "TOO_SMALL": "Mendekat ke kamera",
    "YAW": "Hadap lurus ke kamera",
    "DARK": "Terlalu gelap",
    "BRIGHT": "Terlalu terang",
    "BLUR": "Buram, diam sebentar",
}


GREEN = (0, 200, 0)  # BGR
YELLOW = (0, 210, 255)


def _label(a: FrameAnalysis, cfg: FaceConfig) -> str:
    """What the box says: a fix to make, "Mendeteksi..." until good, then "Wajah terdeteksi".

    No scores on the crew's screen; a failed liveness reads as still detecting (Abel 2026-12-08).
    """
    if not a.valid:
        reason = a.quality.reason if a.quality else None
        return HINTS.get(reason or "", "Mendeteksi...")
    return "Wajah terdeteksi" if a.live >= cfg.live_threshold else "Mendeteksi..."


def _draw_face(img: Image, a: FrameAnalysis, cfg: FaceConfig) -> Image:
    """The face box: green once good enough to match, yellow before; its label on a tab above."""
    view = img.copy()
    if a.face is None:
        return view
    x, y, w, h = a.face.bbox
    colour = GREEN if a.valid and a.live >= cfg.live_threshold else YELLOW
    cv2.rectangle(view, (x, y), (x + w, y + h), colour, 3)
    label = _label(a, cfg)
    (tw, th), base = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.6, 2)
    top = max(y - th - base - 10, 0)
    cv2.rectangle(view, (x - 1, top), (x + tw + 12, top + th + base + 10), colour, -1)
    cv2.putText(view, label, (x + 6, top + th + 5), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (20, 20, 20), 2)
    return view


def mjpeg(
    source: FrameSource, engine: FaceEngine, cfg: FaceConfig, fps: float = stream.FPS
) -> AsyncIterator[bytes]:
    """Live preview: the camera with the face box (green = good enough to enroll/verify)."""
    return stream.mjpeg(
        source,
        partial(analyze_frame, candidates={}, cfg=cfg, engine=engine),
        partial(_draw_face, cfg=cfg),
        fps,
    )


@router.get("/cameras/{lane}/face.mjpg")
async def face_preview(lane: str, svc: Svc) -> StreamingResponse:
    _, camera = _face_camera(svc, lane)
    return StreamingResponse(
        mjpeg(svc.cameras.get(camera), svc.face, svc.cfg.face), media_type=stream.MEDIA_TYPE
    )


@router.post("/cameras/{lane}/face-frame", status_code=status.HTTP_204_NO_CONTENT)
async def tablet_frame(lane: str, request: Request, svc: Svc) -> Response:
    """A JPEG frame from the tablet's own camera (driver tablet), kept in memory as the newest
    only: the face check and enrollment read it like any camera's latest frame."""
    _, camera = _face_camera(svc, lane)
    source = _source(svc, camera)
    if not isinstance(source, TabletSource):
        raise _problem(409, "NOT_TABLET_CAMERA")
    data = bytearray()
    async for chunk in request.stream():
        data += chunk
        if len(data) > MAX_FRAME_BYTES:
            raise _problem(413, "PHOTO_TOO_LARGE")
    source.push(_decode(bytes(data)))
    return Response(status_code=status.HTTP_204_NO_CONTENT)

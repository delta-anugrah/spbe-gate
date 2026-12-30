"""Face enrollment and face test for the tablet (SPEC-EDGE §6.4, §7 /crews/{id}/enroll).

Faces are stored only as encrypted embeddings (crew id bound as AAD). Photos stay in memory just
long enough to be embedded; a scan that fails leaves one picture on the PC (face_failures.py). A
registration logs its outcome in reason codes and counts, never a picture, an embedding or whose
face it is. Responses carry English reason codes; the tablet turns them into Indonesian text."""

import asyncio
import logging
import time
import uuid
from collections import Counter
from collections.abc import AsyncIterator, Callable, Sequence
from datetime import UTC, datetime
from functools import partial
from typing import Annotated, Literal

import cv2
import numpy as np
from fastapi import APIRouter, File, HTTPException, Query, Request, Response, UploadFile, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from spbe_edge.api import stream
from spbe_edge.api.deps import Services, Svc
from spbe_edge.config import CameraConfig, FaceConfig, PreviewConfig
from spbe_edge.db.models import Company, Crew, FaceTemplate
from spbe_edge.db.repo import next_crew_code
from spbe_edge.devices.base import FrameSource, Image
from spbe_edge.devices.camera import CaptureSource
from spbe_edge.devices.pushed_source import PushedSource
from spbe_edge.face_failures import keep_failure
from spbe_edge.text import aman
from spbe_edge.vision.face import preview
from spbe_edge.vision.face.base import Embedding, FaceEngine
from spbe_edge.vision.face.crypto import encrypt_template
from spbe_edge.vision.face.enroll import EnrollError, Template, enroll, odd_one, registered_as
from spbe_edge.vision.face.guide import Progress
from spbe_edge.vision.face.preview import FaceSeen
from spbe_edge.vision.face.templates import TemplateKeyMismatch, load_templates
from spbe_edge.vision.face.verifier import FrameAnalysis, analyze_frame, verify

log = logging.getLogger(__name__)

router = APIRouter()
CAPTURE_COUNT = 5
FACE_LOCK = 0x46414345  # "FACE": the Postgres advisory lock of the one-face-one-crew check
MIN_TO_COMPARE = 3  # photos: of two that differ, nothing says which is the odd one
CAPTURE_GAP_S = 0.4  # spread the enrollment photos over a couple of seconds
CAPTURE_TIMEOUT_S = 30.0  # all the photos
MAX_UPLOAD_BYTES = 10 * 1024 * 1024
MAX_FRAME_BYTES = 2 * 1024 * 1024  # one pushed camera frame; a 1280x720 JPEG is ~0.1 MB
DEVICE_ID = r"^[A-Za-z0-9-]{8,64}$"  # the pushing page's own random id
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
    created_at: datetime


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
    hint: str | None = None  # why frames did not count: TOO_SMALL|YAW|DARK|BRIGHT|BLUR|NO_FACE


class FaceCameraOut(BaseModel):
    lane: str
    on: bool  # False: switched off on the tablet (closed), or no device sending (driver tablet)
    tablet: bool  # driver tablet: its page pushes the frames (POST /cameras/{lane}/frame)


class FaceCameraIn(BaseModel):
    on: bool


def _problem(code: int, reason: str, /, **extra: object) -> HTTPException:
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
            created_at=crew.created_at,
        )
        for crew, company, n in (await s.execute(q)).all()
    ]


async def _crew(s: AsyncSession, crew_id: uuid.UUID, lock: bool = False) -> Crew:
    crew = await s.get(Crew, crew_id, with_for_update=True if lock else None)
    if crew is None or crew.deleted_at is not None:
        raise _problem(404, "CREW_NOT_FOUND")
    return crew


def _face_camera(svc: Services, lane: str | None) -> tuple[str, CameraConfig]:
    for cfg in svc.cfg.lanes:
        if cfg.face_camera is not None and lane in (None, cfg.id):
            return cfg.id, cfg.face_camera
    raise _problem(404, "NO_FACE_CAMERA", lane=lane)


def _source(svc: Services, camera: CameraConfig) -> FrameSource:
    """The camera to read faces from; 409 while it is switched off (no wait for a timeout)."""
    source = svc.cameras.get(camera)
    if isinstance(source, CaptureSource | PushedSource) and not source.on:
        raise _problem(409, "CAMERA_OFF")
    return source


async def _new_frames(source: FrameSource, deadline: float) -> AsyncIterator[Image]:
    """Each new frame of the camera until the deadline (a time.monotonic() value)."""
    last_ts = None
    while time.monotonic() < deadline:
        latest = source.latest()
        if latest is None or latest[1] == last_ts:
            await asyncio.sleep(0.05)
            continue
        img, last_ts = latest
        yield img


async def _capture(svc: Services, lane: str, camera: CameraConfig) -> tuple[list[Template], Image]:
    """Guided enrollment on the lane's camera: CAPTURE_COUNT frontal photos, shown on the tablet as
    it goes (GET /face/cameras/{lane}/capture)."""
    source = _source(svc, camera)
    if lane in svc.captures:
        raise _problem(409, "CAPTURE_BUSY")
    progress = Progress(CAPTURE_COUNT)
    svc.captures[lane] = progress
    try:
        deadline = time.monotonic() + CAPTURE_TIMEOUT_S
        return await _enroll(svc, await _frontal(svc, source, progress, deadline))
    finally:
        del svc.captures[lane]


def _refused(a: FrameAnalysis, cfg: FaceConfig) -> str | None:
    """Why a frame is no enrollment photo; None: it is one."""
    if a.faces > 1:  # someone behind the crew: wait for them to leave, enroll() refuses it
        return "MULTIPLE_FACES"
    if a.quality is None:
        return "NO_FACE"
    return a.quality.enroll_reason or ("NOT_LIVE" if a.live < cfg.live_threshold else None)


async def _frontal(
    svc: Services, source: FrameSource, progress: Progress, deadline: float
) -> list[Image]:
    """CAPTURE_COUNT frames of one face alone that pass the quality gate and liveness, CAPTURE_GAP_S
    apart. A photo unlike the others is dropped and taken again; two dropped ones that are alike are
    another person in front of the camera, refused at once. On a timeout the 422 names the most
    common problem of the faces seen, with the count of frames per reason and the best
    liveness/sharpness reached (numbers only, no image)."""
    cfg, loop = svc.cfg.face, asyncio.get_running_loop()
    photos: list[tuple[Image, Embedding]] = []
    dropped: list[Embedding] = []
    swapped = False
    seen: Counter[str] = Counter()
    shots: dict[str, Image] = {}  # the last frame refused for each reason
    best_live = best_blur = 0.0
    async for img in _new_frames(source, deadline):
        a = await loop.run_in_executor(None, analyze_frame, img, {}, cfg, svc.face)
        reason = _refused(a, cfg)
        if a.face is not None and reason is None:
            photos.append(
                (img, await loop.run_in_executor(None, svc.face.embedder.embed, img, a.face))
            )
            faces = [e for _, e in photos]
            odd = odd_one(faces, cfg.match_threshold) if len(faces) >= MIN_TO_COMPARE else None
            if odd is None:
                progress.photos, progress.hint = len(photos), None
                if len(photos) == CAPTURE_COUNT:
                    return [photo for photo, _ in photos]
                await asyncio.sleep(CAPTURE_GAP_S)
                continue
            img, face = photos.pop(odd)
            swapped = any(float(face @ d) >= cfg.match_threshold for d in dropped)
            dropped.append(face)
            progress.photos, reason = len(photos), "NOT_SAME_FACE"
        reason = reason or "NO_FACE"
        if a.quality is not None:
            best_blur = max(best_blur, a.quality.blur)
        if a.valid:
            best_live = max(best_live, a.live)
        progress.hint = reason
        seen[reason] += 1
        shots[reason] = img
        if swapped:
            break
    with_face = {k: n for k, n in seen.items() if k != "NO_FACE"}  # says more than an empty frame
    worst = max(with_face, key=with_face.__getitem__) if with_face else "NO_FACE"
    if swapped:
        worst = "NOT_SAME_FACE"
    await keep_failure(svc.cfg.evidence, "register", worst, shots.get(worst))
    raise _problem(
        422,
        worst,
        frames=dict(seen),
        best_live=round(best_live, 2),
        best_blur=round(best_blur),
    )


async def _enroll(svc: Services, images: list[Image]) -> tuple[list[Template], Image]:
    """The templates, and a photo of the face for _refuse_registered()."""
    loop = asyncio.get_running_loop()
    try:
        templates = await loop.run_in_executor(None, enroll, images, svc.face, svc.cfg.face)
    except EnrollError as e:
        shot = images[e.photo - 1] if e.photo else None
        await keep_failure(svc.cfg.evidence, "register", e.reason, shot)
        raise
    return templates, images[0]


async def _face_templates(
    svc: Services, lane: str | None, photos: list[UploadFile] | None = None
) -> tuple[list[Template], Image]:
    """From uploaded photos, or else guided on the lane's face camera; with one photo of it."""
    start = time.monotonic()
    try:
        if photos:
            captured = await _enroll(svc, [_decode(await p.read()) for p in photos])
        else:
            captured = await _capture(svc, *_face_camera(svc, lane))
    except EnrollError as e:
        refused = _problem(422, e.reason, photo=e.photo)
        _log_refused(lane, refused, start)
        raise refused from e
    except HTTPException as e:
        _log_refused(lane, e, start)
        raise
    log.info("face registration lane=%r captured took=%.1fs", lane, time.monotonic() - start)
    return captured


def _log_refused(lane: str | None, e: HTTPException, start: float) -> None:
    """Why the capture failed: `e.detail` holds the reason code and numbers only (_problem)."""
    took = time.monotonic() - start
    log.info("face registration lane=%r refused %s took=%.1fs", lane, e.detail, took)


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


async def _refuse_registered(
    s: AsyncSession,
    svc: Services,
    templates: Sequence[Template],
    own: uuid.UUID | None = None,
    photo: Image | None = None,
) -> None:
    """409 FACE_TAKEN, naming the crew, when the face is another crew's (`own`: the one enrolled
    again): one person, one crew, else the gate's 1:N check may answer the wrong one."""
    # held to the commit: a second tablet saving the same face waits, then sees the first one's
    await s.execute(select(func.pg_advisory_xact_lock(FACE_LOCK)))
    try:
        known = await load_templates(s, svc.face.embedder.name, svc.face_key, None, inactive=True)
    except TemplateKeyMismatch as e:
        raise _problem(500, "TEMPLATE_KEY_MISMATCH") from e
    known.pop(str(own), None)
    photos = [t.embedding for t in templates]
    if (found := registered_as(photos, known, svc.cfg.face.match_threshold)) is None:
        return
    log.info("face registration refused reason=FACE_TAKEN")  # whose face: only in the answer
    await keep_failure(svc.cfg.evidence, "register", "FACE_TAKEN", photo)
    crew = (await _crews(s, svc.face.embedder.name, [uuid.UUID(found)]))[0]
    raise _problem(409, "FACE_TAKEN", name=crew.name, code=crew.code, company=crew.company_name)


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
                code=await next_crew_code(s, body.role),
                name=body.name.strip(),
                role=body.role,
                company_id=company.id,
                consent_at=(draft.consent_at if draft else datetime.now(UTC))
                if body.consent
                else None,
            )
            if draft is not None:
                await _refuse_registered(s, svc, draft.templates)  # saved since the capture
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
    templates, photo = await _face_templates(svc, lane, photos)
    async with svc.sessions() as s, s.begin():
        # the capture took seconds: consent again under the row lock, which a delete waits for
        if (await _crew(s, crew_id, lock=True)).consent_at is None:
            raise _problem(409, "NO_CONSENT")
        await _refuse_registered(s, svc, templates, own=crew_id, photo=photo)
        await s.execute(delete(FaceTemplate).where(FaceTemplate.crew_id == crew_id))
        _add_templates(s, svc, crew_id, templates)
    return EnrollOut(templates=len(templates))


@router.post("/face/drafts", status_code=status.HTTP_201_CREATED)
async def capture_face_draft(body: FaceDraftIn, svc: Svc, lane: str | None = None) -> FaceDraftOut:
    """Registration, face first: capture the face of a crew not saved yet. Its embeddings wait in
    memory for POST /crews with the returned face_token. A registered face is refused here already,
    before anything is typed."""
    if not body.consent:
        raise _problem(409, "NO_CONSENT")
    consent_at = datetime.now(UTC)
    templates, photo = await _face_templates(svc, lane)
    async with svc.sessions() as s:
        await _refuse_registered(s, svc, templates, photo=photo)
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
    on = source.on if isinstance(source, CaptureSource | PushedSource) else True
    return FaceCameraOut(lane=lane, on=on, tablet=isinstance(source, PushedSource))


@router.get("/face/cameras/{lane}/capture")
async def capture_progress(lane: str, svc: Svc) -> Progress | None:
    """The guided enrollment running on the lane's face camera, for the tablet to show; null when
    none runs."""
    return svc.captures.get(_face_camera(svc, lane)[0])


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
    if not isinstance(source, CaptureSource):  # a photo folder or the tablet: nothing to switch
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
    if r.reason != "MATCH":
        await keep_failure(svc.cfg.evidence, "test", r.reason, r.best_frame, r.hint)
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
        hint=r.hint,
    )


SEEN_TTL_S = 1.0  # an open preview hands over its face on every frame; older: it closed


def mjpeg(
    source: FrameSource,
    engine: FaceEngine,
    cfg: FaceConfig,
    on_seen: Callable[[FaceSeen], None] | None = None,
    sent: PreviewConfig = stream.PREVIEW,
) -> AsyncIterator[bytes]:
    """Live preview, nothing drawn over it, sent as `sent` says. With on_seen each frame's face
    goes there, for the tablet to draw itself (GET /cameras/{lane}/face); without, frames are not
    analysed at all."""
    if on_seen is None:
        return stream.mjpeg(source, lambda _img: None, lambda img, _none: img, sent)

    def hand_over(img: Image, a: FrameAnalysis) -> Image:
        on_seen(preview.seen(img, a, cfg))
        return img

    analyze = partial(analyze_frame, candidates={}, cfg=cfg, engine=engine)
    return stream.mjpeg(source, analyze, hand_over, sent)


@router.get("/cameras/{lane}/face.mjpg")
async def face_preview(lane: str, svc: Svc, plain: bool = False) -> StreamingResponse:
    """plain: the crew's own view while enrolling, not analysed (the tablet mirrors it)."""
    _, camera = _face_camera(svc, lane)

    def keep(face: FaceSeen) -> None:
        svc.seen[lane] = (time.monotonic(), face)

    source, cfg = svc.cameras.get(camera), svc.cfg
    frames = mjpeg(source, svc.face, cfg.face, None if plain else keep, cfg.preview)
    return StreamingResponse(frames, media_type=stream.MEDIA_TYPE)


@router.get("/cameras/{lane}/face")
async def face_seen(lane: str, svc: Svc) -> FaceSeen | None:
    """The face in the lane's open preview (face.mjpg), null while none is open."""
    _face_camera(svc, lane)
    at, face = svc.seen.get(lane, (0.0, None))
    return face if time.monotonic() - at < SEEN_TTL_S else None


async def _pushed_image(request: Request) -> Image:
    """The pushed picture, capped while it arrives (the web proxy streams it: no Content-Length)."""
    data = bytearray()
    async for chunk in request.stream():
        data += chunk
        if len(data) > MAX_FRAME_BYTES:
            raise _problem(413, "FRAME_TOO_BIG")
    img = cv2.imdecode(np.frombuffer(bytes(data), np.uint8), cv2.IMREAD_COLOR) if data else None
    if img is None:
        raise _problem(422, "BAD_FRAME")
    return np.asarray(img, np.uint8)


@router.post("/cameras/{lane}/frame", response_model=None)
async def push_frame(
    lane: str,
    svc: Svc,
    request: Request,
    device: Annotated[str, Query(pattern=DEVICE_ID)],
    seen: bool = True,
) -> FaceSeen | Response:
    """A frame of the tablet's own camera (driver tablet); back comes the face the edge sees in
    it, for the tablet to draw. seen=false: only kept, for the guided enrollment's own checks."""
    _, camera = _face_camera(svc, lane)
    source = svc.cameras.get(camera)
    if not isinstance(source, PushedSource):
        raise _problem(409, "NOT_TABLET_CAMERA")
    img = await _pushed_image(request)
    if not source.push(img, device):
        raise _problem(409, "CAMERA_IN_USE")
    if not seen:
        return Response(status_code=status.HTTP_204_NO_CONTENT)
    loop, cfg = asyncio.get_running_loop(), svc.cfg.face
    a = await loop.run_in_executor(None, partial(analyze_frame, img, {}, cfg, svc.face))
    return preview.seen(img, a, cfg)

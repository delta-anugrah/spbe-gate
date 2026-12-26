"""Plate reading for the tablet (SPEC-EDGE §5): pick a source (a lane's ANPR camera, or a dev test
video), watch the live preview, read the plate by voting over anpr.vote_frames frames, and see
whether the vehicle is registered."""

import asyncio
import os
from datetime import UTC, datetime
from functools import partial
from pathlib import Path

import cv2
from fastapi import APIRouter, HTTPException, Response
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from spbe_edge.api import stream
from spbe_edge.api.deps import Services, Svc
from spbe_edge.config import AnprConfig, CameraConfig
from spbe_edge.db import repo
from spbe_edge.db.models import Company
from spbe_edge.devices.base import Image, Playable
from spbe_edge.devices.camera import VIDEO_SUFFIXES
from spbe_edge.vision.anpr.area import ReadArea, within
from spbe_edge.vision.anpr.base import PlateBox, PlateDetector, PlateOcr
from spbe_edge.vision.anpr.capture import PlateCaptures
from spbe_edge.vision.anpr.fakes import FakeDetector
from spbe_edge.vision.anpr.pipeline import FrameReading, read_frame, read_plate
from spbe_edge.vision.anpr.plate_rules import normalize

router = APIRouter(prefix="/anpr")
TEST_VIDEOS_ENV = "SPBE_ANPR_TEST_VIDEOS"  # optional: folder of extra recorded gate videos


class SourceOut(BaseModel):
    id: str  # "lane:IN-1" | "video:<file name>"
    label: str
    video: bool  # a recorded video: the tablet can play and pause it


class PlaybackIn(BaseModel):
    source: str
    playing: bool


class PlaybackOut(BaseModel):
    playing: bool


class VehicleOut(BaseModel):
    plate: str
    type: str
    company: str


class PlateOut(BaseModel):
    display: str  # B 9123 KXA
    key: str  # B9123KXA, what the gate matches a reading on


class ReadIn(BaseModel):
    source: str


class ReadOut(BaseModel):
    plate: str | None  # None: no plate-shaped text in any frame
    key: str | None
    conf: float
    raw_text: str | None
    votes: int
    frames: int
    vehicle: VehicleOut | None  # None: not a registered (active) vehicle


class CaptureOut(BaseModel):
    plate: str
    key: str
    conf: float
    raw_text: str
    at: datetime  # UTC: when this plate was first read
    vehicle: VehicleOut | None


class ScanOut(BaseModel):
    at: datetime  # UTC: when the preview last analysed a frame
    age_s: float  # seconds since `at`, on the edge's clock (the tablet's may be off)
    texts: int
    plate: str | None


Source = tuple[str, CameraConfig, ReadArea | None]  # label, camera, the part the read looks at


def _sources(svc: Services) -> dict[str, Source]:
    """id -> source. Lanes that share one physical camera are listed once, with the first's area."""
    out: dict[str, Source] = {}
    first: dict[tuple[str, str], str] = {}
    for lane in svc.cfg.lanes:
        if svc.anpr_cameras.missing(lane):
            continue
        cam = svc.anpr_cameras.for_lane(lane)
        if (sid := first.get((cam.driver, cam.url))) is not None:
            label, _, area = out[sid]
            out[sid] = (f"{label}, {lane.id}", cam, area)
            continue
        sid = first[(cam.driver, cam.url)] = f"lane:{lane.id}"
        out[sid] = (f"Kamera {lane.id}", cam, svc.anpr_cameras.area_for(lane))
    folder = os.environ.get(TEST_VIDEOS_ENV)
    if folder and Path(folder).is_dir():
        for p in sorted(Path(folder).iterdir()):
            if p.suffix.lower() in VIDEO_SUFFIXES:
                out[f"video:{p.name}"] = (
                    f"Video {p.name}",
                    CameraConfig(url=str(p), driver="file"),
                    None,
                )
    return out


def _source(svc: Services, source: str) -> Source:
    if (found := _sources(svc).get(source)) is None:  # only listed ids: no path from the client
        raise HTTPException(404, {"reason": "UNKNOWN_SOURCE"})
    return found


def _camera(svc: Services, source: str) -> CameraConfig:
    return _source(svc, source)[1]


def _is_video(cam: CameraConfig) -> bool:
    return cam.driver == "file" and Path(cam.url).suffix.lower() in VIDEO_SUFFIXES


def _video(svc: Services, source: str) -> Playable:
    cam = _camera(svc, source)
    if not _is_video(cam) or not isinstance(video := svc.cameras.get(cam), Playable):
        raise HTTPException(409, {"reason": "NOT_A_VIDEO"})  # a live camera keeps running
    return video


def _models(svc: Services) -> tuple[PlateDetector, PlateOcr]:
    if svc.anpr is None:
        raise HTTPException(503, {"reason": "NO_ANPR_MODELS"})
    return svc.anpr


Found = tuple[list[PlateBox], FrameReading | None]


def _find_plates(img: Image, detector: PlateDetector, ocr: PlateOcr, cfg: AnprConfig) -> Found:
    boxes = detector.detect(img)
    return boxes, read_frame(img, FakeDetector(boxes), ocr, cfg)  # reuse this frame's boxes


def _find_and_capture(
    img: Image,
    source: str,
    plates: PlateCaptures,
    detector: PlateDetector,
    ocr: PlateOcr,
    cfg: AnprConfig,
) -> Found:
    """The live preview's analysis: also offers the frame as the source's plate picture."""
    found = _find_plates(img, detector, ocr, cfg)
    plates.offer(source, img, found[1], len(found[0]))
    return found


async def _vehicle(svc: Services, key: str) -> VehicleOut | None:
    async with svc.sessions() as s:
        if (v := await repo.vehicle_by_plate_key(s, key)) is None:
            return None
        company = await s.get(Company, v.company_id)
        return VehicleOut(
            plate=v.plate_display, type=v.type, company=company.name if company else ""
        )


def _draw_plates(img: Image, found: Found) -> Image:
    boxes, reading = found
    view = img.copy()
    line = max(2, img.shape[1] // 480)
    for b in boxes:
        x, y, w, h = b.bbox
        cv2.rectangle(view, (x, y), (x + w, y + h), (0, 140, 255), line)
    if reading is not None:
        x, y, w, h = reading.box.bbox
        cv2.rectangle(view, (x, y), (x + w, y + h), (0, 200, 0), line + 1)
        scale = max(0.8, img.shape[1] / 1200)
        cv2.putText(
            view,
            reading.plate.display,
            (x, max(y - 12, 30)),
            cv2.FONT_HERSHEY_SIMPLEX,
            scale,
            (0, 200, 0),
            line + 1,
        )
        _zoom_plate(view, img, reading.box)
    return view


def _zoom_plate(view: Image, img: Image, box: PlateBox) -> None:
    """The plate enlarged in the picture's top-right corner, from the clean frame: on a wide yard
    view the read plate is a few dozen pixels, too small to check the read by eye."""
    x, y, w, h = box.bbox
    pad = max(h // 2, 4)
    fh, fw = img.shape[:2]
    crop = img[max(y - pad, 0) : min(y + h + pad, fh), max(x - pad, 0) : min(x + w + pad, fw)]
    if crop.size == 0:
        return
    scale = min(fw / 3 / crop.shape[1], fh / 3 / crop.shape[0])
    if scale <= 1:
        return  # already big enough where it is
    zoom = cv2.resize(crop, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
    zh, zw = zoom.shape[:2]
    m = max(4, fw // 100)
    x0 = fw - zw - m
    view[m : m + zh, x0 : x0 + zw] = zoom
    cv2.rectangle(view, (x0, m), (x0 + zw - 1, m + zh - 1), (0, 200, 0), max(2, fw // 480))


@router.get("/sources")
async def list_sources(svc: Svc) -> list[SourceOut]:
    return [
        SourceOut(id=sid, label=label, video=_is_video(cam))
        for sid, (label, cam, _) in _sources(svc).items()
    ]


@router.get("/playback")
async def playback(source: str, svc: Svc) -> PlaybackOut:
    return PlaybackOut(playing=_video(svc, source).playing)


@router.put("/playback")
async def set_playback(body: PlaybackIn, svc: Svc) -> PlaybackOut:
    """Play or pause a test video; paused, the live view and the capture hold the frame."""
    video = _video(svc, body.source)
    if body.playing:
        video.play()
    else:
        video.pause()
    return PlaybackOut(playing=video.playing)


@router.get("/preview.mjpg")
async def preview(source: str, svc: Svc) -> StreamingResponse:
    detector, ocr = _models(svc)
    _, cam, area = _source(svc, source)
    camera = svc.cameras.get(cam)
    find = partial(
        _find_and_capture,
        source=source,
        plates=svc.plates,
        detector=within(detector, area),
        ocr=ocr,
        cfg=svc.cfg.anpr,
    )
    # a clean live view: the analysis only feeds the capture beside it (drawn there)
    frames = stream.mjpeg(camera, find, lambda img, _found: img, svc.cfg.preview)
    return StreamingResponse(frames, media_type=stream.MEDIA_TYPE)


@router.get("/capture")
async def capture(source: str, svc: Svc) -> CaptureOut | None:
    """The last plate the live preview of this source read, kept until a different plate is
    read; null before the first one. Its picture: /anpr/capture.jpg."""
    _camera(svc, source)
    if (c := svc.plates.latest(source)) is None:
        return None
    r = c.reading
    return CaptureOut(
        plate=r.plate.display,
        key=r.plate.key,
        conf=r.conf,
        raw_text=r.raw_text,
        at=c.at,
        vehicle=await _vehicle(svc, r.plate.key),
    )


@router.get("/scan")
async def scan(source: str, svc: Svc) -> ScanOut | None:
    """The live preview's last analysis of this source, plate or not; null before the first. A
    stale `at` means the preview stopped analysing (no viewer, or the camera sends nothing)."""
    _camera(svc, source)
    if (s := svc.plates.scan(source)) is None:
        return None
    age = (datetime.now(UTC) - s.at).total_seconds()
    return ScanOut(at=s.at, age_s=age, texts=s.texts, plate=s.plate)


@router.get("/capture.jpg")
async def capture_picture(source: str, svc: Svc) -> Response:
    _camera(svc, source)
    if (c := svc.plates.latest(source)) is None:
        raise HTTPException(404, {"reason": "NO_CAPTURE"})
    jpg = await asyncio.get_running_loop().run_in_executor(
        None, lambda: stream.jpeg(_draw_plates(c.frame, ([], c.reading)))
    )
    return Response(jpg, media_type="image/jpeg")


@router.get("/plate")
async def plate(text: str) -> PlateOut:
    """A typed plate in the form the ANPR reads it: the web app registers vehicles with it."""
    if (p := normalize(text)) is None:
        raise HTTPException(422, {"reason": "BAD_PLATE"})
    return PlateOut(display=p.display, key=p.key)


@router.post("/read")
async def read(body: ReadIn, svc: Svc) -> ReadOut:
    detector, ocr = _models(svc)
    cfg = svc.cfg.anpr
    _, cam, area = _source(svc, body.source)
    r = await read_plate(svc.cameras.get(cam), within(detector, area), ocr, cfg)
    if r is None:
        return ReadOut(
            plate=None,
            key=None,
            conf=0.0,
            raw_text=None,
            votes=0,
            frames=cfg.vote_frames,
            vehicle=None,
        )
    vehicle = await _vehicle(svc, r.key)
    return ReadOut(
        plate=r.plate,
        key=r.key,
        conf=r.conf,
        raw_text=r.raw_text,
        votes=r.votes,
        frames=cfg.vote_frames,
        vehicle=vehicle,
    )

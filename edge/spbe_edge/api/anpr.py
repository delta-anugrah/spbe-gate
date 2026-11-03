"""Plate reading for the tablet (SPEC-EDGE §5): pick a source (a lane's ANPR camera, or a dev test
video), watch the live preview, read the plate by voting over anpr.vote_frames frames, and see
whether the vehicle is registered."""

import os
from functools import partial
from pathlib import Path

import cv2
from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from spbe_edge.api import stream
from spbe_edge.api.deps import Services, Svc
from spbe_edge.config import AnprConfig, CameraConfig
from spbe_edge.db import repo
from spbe_edge.db.models import Company
from spbe_edge.devices.base import Image
from spbe_edge.devices.camera import VIDEO_SUFFIXES
from spbe_edge.vision.anpr.base import PlateBox, PlateDetector, PlateOcr
from spbe_edge.vision.anpr.fakes import FakeDetector
from spbe_edge.vision.anpr.pipeline import FrameReading, read_frame, read_plate

router = APIRouter(prefix="/anpr")
TEST_VIDEOS_ENV = "SPBE_ANPR_TEST_VIDEOS"  # optional: folder of extra recorded gate videos


class SourceOut(BaseModel):
    id: str  # "lane:IN-1" | "video:<file name>"
    label: str


class VehicleOut(BaseModel):
    plate: str
    type: str
    company: str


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


def _sources(svc: Services) -> dict[str, tuple[str, CameraConfig]]:
    """id -> (label, camera). Lanes that share one physical camera are listed once."""
    out: dict[str, tuple[str, CameraConfig]] = {}
    first: dict[tuple[str, str], str] = {}
    for lane in svc.cfg.lanes:
        cam = lane.anpr_camera
        if (sid := first.get((cam.driver, cam.url))) is not None:
            out[sid] = (f"{out[sid][0]}, {lane.id}", cam)
            continue
        sid = first[(cam.driver, cam.url)] = f"lane:{lane.id}"
        out[sid] = (f"Kamera {lane.id}", cam)
    folder = os.environ.get(TEST_VIDEOS_ENV)
    if folder and Path(folder).is_dir():
        for p in sorted(Path(folder).iterdir()):
            if p.suffix.lower() in VIDEO_SUFFIXES:
                out[f"video:{p.name}"] = (
                    f"Video {p.name}",
                    CameraConfig(url=str(p), driver="file"),
                )
    return out


def _camera(svc: Services, source: str) -> CameraConfig:
    if (found := _sources(svc).get(source)) is None:  # only listed ids: no path from the client
        raise HTTPException(404, {"reason": "UNKNOWN_SOURCE"})
    return found[1]


def _models(svc: Services) -> tuple[PlateDetector, PlateOcr]:
    if svc.anpr is None:
        raise HTTPException(503, {"reason": "NO_ANPR_MODELS"})
    return svc.anpr


Found = tuple[list[PlateBox], FrameReading | None]


def _find_plates(img: Image, detector: PlateDetector, ocr: PlateOcr, cfg: AnprConfig) -> Found:
    boxes = detector.detect(img)
    return boxes, read_frame(img, FakeDetector(boxes), ocr, cfg)  # reuse this frame's boxes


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
    return view


@router.get("/sources")
async def list_sources(svc: Svc) -> list[SourceOut]:
    return [SourceOut(id=sid, label=label) for sid, (label, _) in _sources(svc).items()]


@router.get("/preview.mjpg")
async def preview(source: str, svc: Svc) -> StreamingResponse:
    detector, ocr = _models(svc)
    find = partial(_find_plates, detector=detector, ocr=ocr, cfg=svc.cfg.anpr)
    camera = svc.cameras.get(_camera(svc, source))
    return StreamingResponse(stream.mjpeg(camera, find, _draw_plates), media_type=stream.MEDIA_TYPE)


@router.post("/read")
async def read(body: ReadIn, svc: Svc) -> ReadOut:
    detector, ocr = _models(svc)
    cfg = svc.cfg.anpr
    r = await read_plate(svc.cameras.get(_camera(svc, body.source)), detector, ocr, cfg)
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
    vehicle = None
    async with svc.sessions() as s:
        if (v := await repo.vehicle_by_plate_key(s, r.key)) is not None:
            company = await s.get(Company, v.company_id)
            vehicle = VehicleOut(
                plate=v.plate_display, type=v.type, company=company.name if company else ""
            )
    return ReadOut(
        plate=r.plate,
        key=r.key,
        conf=r.conf,
        raw_text=r.raw_text,
        votes=r.votes,
        frames=cfg.vote_frames,
        vehicle=vehicle,
    )

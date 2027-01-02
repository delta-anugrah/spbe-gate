"""The gate lanes for the tablet (SPEC-EDGE §7): each lane's LaneController
(orchestrator/controller.py) behind HTTP, its snapshot as the answer. A lane on a modbus_tcp IO
module, or an esp32_http board with `loops`, reads its loop and opens its barrier there; on a
usb_hid or loopless esp32_http relay board it only opens its barrier there. The tablet's
arrive/leave stay as the manual way (and the only one on a sim module or a loopless board).
Tags come from the readers set on the Reader RFID page
(devices/rfid_readers.py); the tablet can still report one, and the plate if the ANPR misses."""

import asyncio
import logging
import re
import uuid
from collections.abc import Awaitable
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, File, Header, HTTPException, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, Field

from spbe_edge.api import face as face_api
from spbe_edge.api import stream
from spbe_edge.api.deps import Services, Svc
from spbe_edge.db.models import SiteEvent
from spbe_edge.device_history import DeviceHistory
from spbe_edge.devices.esp32_loop import Esp32LoopDoor
from spbe_edge.devices.finder import follow
from spbe_edge.devices.io import LaneIo, link_portals
from spbe_edge.devices.io_build import build, has_loop
from spbe_edge.devices.io_esp32 import Esp32HttpRelay
from spbe_edge.devices.io_modbus import ModbusTcpIoModule
from spbe_edge.devices.speaker import GateSpeaker
from spbe_edge.event_photos import EventPhotos
from spbe_edge.events import EventRecorder
from spbe_edge.evidence import EvidenceService, Kind, photo_path, try_path
from spbe_edge.face_failures import sweep
from spbe_edge.orchestrator.controller import LaneController, Refused
from spbe_edge.text import REASON_MIN, aman
from spbe_edge.topics import LaneSnapshot
from spbe_edge.vision.anpr.claude import build_claude_reader
from spbe_edge.vision.anpr.pipeline import read_frame
from spbe_edge.vision.anpr.plate_rules import normalize
from spbe_edge.vision.anpr.service import AnprService
from spbe_edge.vision.face.service import FaceService

log = logging.getLogger(__name__)
router = APIRouter(prefix="/lanes")
tries = APIRouter()  # the plate read tries' pictures, outside /lanes
EPC = re.compile(r"[0-9A-F]{8,64}")  # hex; a Gen2 tag's EPC is usually 96 bits, 24 characters
IO_KEY = "io"  # the device finder's key prefix for an IO module


def _epc(raw: str) -> str:
    """A tag as the reader or its label prints it; the web app registers tags with the same rule."""
    epc = re.sub(r"[\s:-]", "", raw).upper()
    if not EPC.fullmatch(epc):
        raise HTTPException(422, {"reason": "BAD_EPC"})
    return epc


def start_lanes(svc: Services) -> None:
    """A controller per configured lane on the bus, with the face check and the plate read that
    answer it, and the loop and barrier of a lane on a modbus_tcp IO module or an esp32_http board
    with loops (whose pushes the loop door takes; the barrier only on a usb_hid or loopless relay
    board; a sim module stays the tablet's arrive/leave); once per process."""
    if svc.lanes:
        return
    speaker = GateSpeaker(svc.cfg.speaker)  # one for every lane: its clips never overlap
    svc.speakers.append(speaker)
    for lane in svc.cfg.lanes:
        svc.lanes[lane.id] = LaneController(
            lane, svc.cfg, svc.sessions, svc.bus, svc.clock, speaker
        )
        svc.lanes[lane.id].held = lambda: svc.hold.on(svc.clock.now())
        svc.lanes[lane.id].photo = svc.foto.ambil
    face = FaceService(
        svc.cfg, svc.sessions, svc.face, svc.cameras, svc.face_key, svc.bus, svc.clock
    )
    photos = EventPhotos(svc.cfg.cctv, svc.sessions, svc.clock)

    def passed(passage: SiteEvent, grab: uuid.UUID | None) -> None:
        if grab is not None:
            photos.attach(passage.id, grab)

    jobs = [
        *(c.run() for c in svc.lanes.values()),
        face.run(),
        speaker.run(),
        svc.rfid.run(),
        svc.anpr_cameras.run(),
        EvidenceService(svc.cfg, svc.cameras, svc.bus, svc.anpr_cameras.for_lane).run(),
        sweep(svc.cfg.evidence),
        svc.foto.sapu(),
        DeviceHistory(svc.sessions, svc.clock, lambda: _flat(svc.device_states())).run(),
        EventRecorder(
            svc.cfg,
            svc.sessions,
            svc.bus,
            svc.clock,
            emergency=lambda lane: bool((io := svc.lane_io.get(lane)) and io.emergency()),
            came=photos.at_loop,
            passed=passed,
        ).run(),
        photos.run(),
    ]
    if svc.anpr is not None:
        detector, ocr = svc.anpr
        plates = AnprService(
            svc.cfg,
            detector,
            ocr,
            svc.cameras,
            svc.bus,
            svc.clock,
            svc.anpr_cameras.for_lane,
            svc.anpr_cameras.loaded,  # opens each lane's plate camera once the page's rows are in
            svc.anpr_cameras.snapshot_for,  # full-resolution pictures first, the stream if none
            build_claude_reader(svc.cfg.anpr.claude),
            area_for=svc.anpr_cameras.area_for,
        )
        object.__setattr__(svc, "plate_reader", plates)  # frozen; for "Baca plat lagi"
        jobs.append(plates.run())
    for mod in svc.cfg.devices.io_modules:
        if (built := build(mod)) is not None:
            if isinstance(
                built, ModbusTcpIoModule
            ):  # where the finder last found it; config.yaml is read-only
                built.host = svc.finder.host_for(f"{IO_KEY}:{mod.id}", mod.host)
            svc.io[mod.id] = built
            if isinstance(built, Esp32HttpRelay):
                jobs.append(built.watch())
    # shortcut: only Modbus modules are followed by MAC; esp32_http keeps its configured host
    modbus = {k: v for k, v in svc.io.items() if isinstance(v, ModbusTcpIoModule)}
    if modbus:
        jobs.append(follow(svc.finder, modbus, IO_KEY))
    pulse_ms = svc.cfg.timeouts.barrier_pulse_ms

    async def record(lane_id: str, payload: dict[str, str | None]) -> None:
        from spbe_edge.api.barrier import _record  # barrier.py imports this module

        await _record(svc, lane_id, payload)

    for lane in svc.cfg.lanes:
        if (module := svc.io.get(lane.io.module)) is not None:
            loop = has_loop(module, lane.io.loop_input)  # none: the tablet stays the loop
            svc.lanes[lane.id].loop_sensor = loop  # the tablet's Selesai shows only without it
            reverse_s = svc.cfg.timeouts.barrier_reverse_s
            io = LaneIo(lane, module, pulse_ms, svc.bus, svc.clock, loop, reverse_s, record)
            svc.lane_io[lane.id] = io
            svc.lanes[lane.id].loop_lost = io.loop_lost
            svc.lanes[lane.id].arms, svc.lanes[lane.id].left_up = io.position, io.left_up
            jobs.append(io.run())
    link_portals(svc.lane_io.values())
    link_lanes(svc)
    boards = [m for m in svc.io.values() if isinstance(m, Esp32HttpRelay) and m.loops]
    if boards:  # their loop changes, pushed over the hotspot
        jobs.append(Esp32LoopDoor(boards).run())
    svc.tasks.extend(asyncio.create_task(job) for job in jobs)


def _flat(states: dict[str, dict[str, bool]]) -> dict[str, bool]:
    return {f"{kind}:{code}": up for kind, by in states.items() for code, up in by.items()}


def link_lanes(svc: Services) -> None:
    """Controllers through one portal (LaneIo.sharing): one truck at a time, a tag that just
    passed rests on all of them, and a loop they all stand on starts no pass. Again after the
    Palang tab changes a lane's relays."""
    for io in svc.lane_io.values():
        lane = svc.lanes[io.lane.id]
        lane.portal = [svc.lanes[o.lane.id] for o in io.sharing]
        lane.loop_shared = lane.loop_sensor and any(
            o.lane.io.loop_input == io.lane.io.loop_input for o in io.sharing
        )


async def stop_lanes(svc: Services) -> None:
    """Stop the lanes and their services (shutdown, tests): they use the cameras, the DB and the
    IO modules."""
    for task in svc.tasks:
        task.cancel()
    await asyncio.gather(*svc.tasks, return_exceptions=True)
    svc.tasks.clear()
    await svc.foto.stop()
    svc.lanes.clear()
    svc.speakers.clear()
    svc.lane_io.clear()
    for module in svc.io.values():
        module.close()
    svc.io.clear()


class LaneInfo(BaseModel):
    id: str
    direction: str
    purpose: str
    face_required: bool


class PlateReadOut(BaseModel):
    conf: float
    raw_text: str  # what the OCR saw, before the Indonesian plate rules


class PlatePhotoOut(LaneSnapshot):
    plate_read: PlateReadOut


class RfidIn(BaseModel):
    epc: str


class SkipRestIn(BaseModel):
    plate: str | None  # the snapshot's tag_rest: another truck's rest is not skipped


class PickIn(BaseModel):
    vehicle_id: uuid.UUID  # one of the snapshot's tag_choices


class PlateIn(BaseModel):
    plate: str


class DocumentIn(BaseModel):
    type: str
    number: str  # as printed on the paper; spaces and case fold. Checked by the route (400)


class ChecklistIn(BaseModel):
    apd_ok: bool
    seal_ok: bool | None = None  # skid tank
    qty_ok: bool | None = None  # agent truck
    notes: str | None = Field(default=None, max_length=500)


class ExitQtyIn(BaseModel):
    qty: float | None = Field(default=None, gt=0)  # cylinders (required) or kg (None: the SPA's)


class OverrideIn(BaseModel):
    action: Literal["allow", "reject"]
    reason: str = Field(min_length=REASON_MIN, max_length=500)  # says why, for the logbook


def _lane(svc: Services, lane_id: str) -> LaneController:
    start_lanes(svc)
    lane = svc.lanes.get(lane_id)
    if lane is None:
        raise HTTPException(404, {"reason": "UNKNOWN_LANE"})
    return lane


async def _answer(lane: LaneController, action: Awaitable[None]) -> LaneSnapshot:
    try:
        await action
    except Refused as e:
        raise HTTPException(e.status, {"reason": e.reason}) from e
    return lane.snapshot()


@router.get("")
async def list_lanes(svc: Svc) -> list[LaneInfo]:
    return [
        LaneInfo(id=c.id, direction=c.direction, purpose=c.purpose, face_required=c.face_required)
        for c in svc.cfg.lanes
    ]


@router.get("/{lane_id}")
async def lane_state(lane_id: str, svc: Svc) -> LaneSnapshot:
    lane = _lane(svc, lane_id)
    return await _answer(lane, lane.tick())  # timeouts also come due as the tablet polls


# small: at 1280 px and 5 fps it took 1.5 MB/s and held up every other request over a slow line
PLATE_PREVIEW_FPS = 2.0
PLATE_PREVIEW = {"max_width": 480, "quality": 60}


@router.get("/{lane_id}/plate.mjpg")
async def plate_preview(lane_id: str, svc: Svc) -> StreamingResponse:
    """The lane's plate camera as it is, not analysed (the Gate page's small preview)."""
    lane = next((c for c in svc.cfg.lanes if c.id == lane_id), None)
    if lane is None:
        raise HTTPException(404, {"reason": "UNKNOWN_LANE"})
    camera = svc.cameras.get(svc.anpr_cameras.for_lane(lane))
    preview = svc.cfg.preview.model_copy(update=PLATE_PREVIEW)
    fps = min(PLATE_PREVIEW_FPS, preview.fps)
    frames = stream.mjpeg(camera, lambda _img: None, lambda img, _none: img, preview, fps)
    return StreamingResponse(frames, media_type=stream.MEDIA_TYPE)


@router.get("/{lane_id}/photo/{attempt_id}/{kind}.jpg")
async def photo(lane_id: str, attempt_id: uuid.UUID, kind: Kind, svc: Svc) -> FileResponse:
    """A pass's evidence photo (plate, face), kept on the PC for evidence.retention_days."""
    _lane(svc, lane_id)
    folder = svc.cfg.evidence.dir
    path = photo_path(Path(folder), attempt_id, kind) if folder else None
    if path is None or not path.is_file():
        raise HTTPException(404, {"reason": "NO_PHOTO"})
    cache = {"Cache-Control": "private, max-age=86400"}  # a pass's photo never changes
    return FileResponse(path, media_type="image/jpeg", headers=cache)


@tries.get("/plate-checks/{attempt_id}/{n}.jpg")
async def try_photo(attempt_id: uuid.UUID, n: int, svc: Svc) -> FileResponse:
    """The picture of one plate read try. Not under /lanes, which a gate keeper reads: the
    camera's misreads are the Developer's alone."""
    folder = svc.cfg.evidence.dir
    path = try_path(Path(folder), attempt_id, n) if folder else None
    if path is None or not path.is_file():
        raise HTTPException(404, {"reason": "NO_PHOTO"})
    cache = {"Cache-Control": "private, max-age=86400"}
    return FileResponse(path, media_type="image/jpeg", headers=cache)


@router.post("/{lane_id}/arrive")
async def arrive(lane_id: str, svc: Svc) -> LaneSnapshot:
    """A vehicle on the loop, as the gate keeper sees it (the IO module's loop also reports it)."""
    lane = _lane(svc, lane_id)
    return await _answer(lane, lane.arrive())


@router.post("/{lane_id}/rfid")
async def rfid(lane_id: str, body: RfidIn, svc: Svc) -> LaneSnapshot:
    """A tag read: a desk reader typing into the tablet, until the gate reader's driver."""
    lane, epc = _lane(svc, lane_id), _epc(body.epc)
    return await _answer(lane, lane.rfid(epc))


@router.post("/{lane_id}/plate")
async def plate(
    lane_id: str,
    body: PlateIn,
    svc: Svc,
    x_staff_id: Annotated[uuid.UUID | None, Header()] = None,
) -> LaneSnapshot:
    """A plate typed by the gate keeper (the ANPR's own reads come over the bus): a manual
    identity, by whom the web proxy says."""
    lane = _lane(svc, lane_id)
    if (p := normalize(body.plate)) is None:
        raise HTTPException(422, {"reason": "BAD_PLATE"})
    return await _answer(lane, lane.plate(p, typed=True, staff_id=x_staff_id))


@router.post("/{lane_id}/pick-vehicle")
async def pick_vehicle(
    lane_id: str,
    body: PickIn,
    svc: Svc,
    x_staff_id: Annotated[uuid.UUID, Header()],  # the web proxy sets it from the session
) -> LaneSnapshot:
    """HOLD TAG_CHOICE: which of the trucks read stands at the gate, by whom the web proxy says."""
    lane = _lane(svc, lane_id)
    return await _answer(lane, lane.pick(body.vehicle_id, x_staff_id))


@router.post("/{lane_id}/plate-photo")
async def plate_photo(
    lane_id: str, svc: Svc, photo: Annotated[UploadFile, File()]
) -> PlatePhotoOut:
    """A truck photo read the way the lane's ANPR camera would read a frame (simulation, until the
    gate camera is in). On an idle lane the truck arrives with it. The photo is not kept."""
    lane = _lane(svc, lane_id)
    if svc.anpr is None:
        raise HTTPException(503, {"reason": "NO_ANPR_MODELS"})
    detector, ocr = svc.anpr
    img = face_api._decode(await photo.read())
    loop = asyncio.get_running_loop()
    r = await loop.run_in_executor(None, read_frame, img, detector, ocr, svc.cfg.anpr)
    if r is None:
        raise HTTPException(422, {"reason": "NO_PLATE_IN_PHOTO"})
    snap = await _answer(lane, lane.plate(r.plate, arriving=True))
    read = PlateReadOut(conf=r.conf, raw_text=r.raw_text)
    return PlatePhotoOut(**snap.model_dump(), plate_read=read)


@router.post("/{lane_id}/reread-plate")
async def reread_plate(lane_id: str, svc: Svc) -> LaneSnapshot:
    """ "Baca plat lagi" (Abel 2026-12-17): the lane's plate read again as while IDENTIFYING
    (AnprService.read_once: the local read and Claude side by side, up to identify_s); the ANPR
    reads by itself only then. Nothing read: "plat tidak terbaca" again and 422 NO_PLATE_READ."""
    lane = _lane(svc, lane_id)
    if not lane.machine.rereads_plate():  # before the camera's seconds, not after
        raise HTTPException(409, {"reason": "NOT_REREADING"})
    if svc.plate_reader is None:
        raise HTTPException(503, {"reason": "NO_ANPR_MODELS"})
    if lane_id in svc.rereading:  # one at a time per lane: each read can spend Claude calls
        raise HTTPException(409, {"reason": "REREAD_BUSY"})
    svc.rereading.add(lane_id)
    try:
        got = await svc.plate_reader.read_once(lane.lane, lane.attempt_id or uuid.uuid4())
    finally:
        svc.rereading.discard(lane_id)
    found = normalize(got[0]) if got else None
    if found is None:
        await _answer(lane, lane.plate_missed())
        raise HTTPException(422, {"reason": "NO_PLATE_READ"})
    return await _answer(lane, lane.plate(found, reread=True))


@router.post("/{lane_id}/document")
async def document(
    lane_id: str,
    body: DocumentIn,
    svc: Svc,
    x_staff_id: Annotated[uuid.UUID, Header()],  # the web proxy sets it from the session
) -> LaneSnapshot:
    """The SPA / LO number the gate keeper typed, while the lane waits at DOC_CHECK or is held on
    a DOC_* code (a retype). A blank number goes on without a document (Abel 2026-12-22: the
    document is optional), silently. Who typed it goes in the logbook."""
    if body.type not in ("SPA", "LO"):
        raise HTTPException(400, {"reason": "BAD_TYPE"})
    if len(body.number) > 50:
        raise HTTPException(400, {"reason": "BAD_NUMBER"})
    lane = _lane(svc, lane_id)
    return await _answer(lane, lane.document(body.type, body.number, x_staff_id))


@router.post("/{lane_id}/checklist")
async def checklist(lane_id: str, body: ChecklistIn, svc: Svc) -> LaneSnapshot:
    lane = _lane(svc, lane_id)
    done = lane.checklist(
        apd_ok=body.apd_ok, seal_ok=body.seal_ok, qty_ok=body.qty_ok, notes=body.notes
    )
    return await _answer(lane, done)


@router.post("/{lane_id}/ppe")
async def apd(lane_id: str, svc: Svc) -> LaneSnapshot:
    """The gate keeper ticked the APD box at the checklist: "APD lengkap" is heard at once, before
    the checklist is saved; anywhere else it changes nothing."""
    lane = _lane(svc, lane_id)
    return await _answer(lane, lane.apd())


@router.post("/{lane_id}/override")
async def override(
    lane_id: str,
    body: OverrideIn,
    svc: Svc,
    x_staff_id: Annotated[uuid.UUID | None, Header()] = None,
) -> LaneSnapshot:
    """The gate keeper's answer to a HOLD, with the reason (SPEC-EDGE §4.1). The web proxy sets
    x-staff-id from the signed-in session."""
    if not aman(body.reason):
        raise HTTPException(422, {"reason": "UNSAFE_TEXT"})
    lane = _lane(svc, lane_id)
    return await _answer(lane, lane.override(body.action, body.reason, x_staff_id))


class CancelVisitIn(BaseModel):
    visit_id: uuid.UUID  # the visit the tablet showed: a newer read must not swap it
    reason: str = Field(min_length=REASON_MIN, max_length=500)  # says why, for the logbook


@router.post("/{lane_id}/cancel-visit")
async def cancel_visit(
    lane_id: str,
    body: CancelVisitIn,
    svc: Svc,
    x_staff_id: Annotated[uuid.UUID | None, Header()] = None,
) -> LaneSnapshot:
    """Lane IN: close the open visit of the vehicle the lane shows inside, with the reason."""
    if not aman(body.reason):
        raise HTTPException(422, {"reason": "UNSAFE_TEXT"})
    lane = _lane(svc, lane_id)
    return await _answer(lane, lane.cancel_visit(body.visit_id, body.reason, x_staff_id))


@router.post("/{lane_id}/retry-face")
async def retry_face(lane_id: str, svc: Svc) -> LaneSnapshot:
    lane = _lane(svc, lane_id)
    return await _answer(lane, lane.retry_face())


class ModeIn(BaseModel):
    mode: Literal["AUTO", "MANUAL"]


@router.put("/{lane_id}/mode")
async def set_mode(
    lane_id: str,
    body: ModeIn,
    svc: Svc,
    x_staff_id: Annotated[uuid.UUID | None, Header()] = None,
) -> LaneSnapshot:
    """The Gate page's Otomatis / Manual switch (migration 0037), kept on the PC."""
    lane = _lane(svc, lane_id)
    return await _answer(lane, lane.set_mode(body.mode, x_staff_id))


@router.post("/{lane_id}/scan")
async def start_scan(lane_id: str, svc: Svc) -> LaneSnapshot:
    """ "Mulai scan" on a MANUAL lane: the next tag within SCAN_WINDOW starts the pass."""
    lane = _lane(svc, lane_id)
    return await _answer(lane, lane.start_scan())


@router.delete("/{lane_id}/scan")
async def cancel_scan(lane_id: str, svc: Svc) -> LaneSnapshot:
    """The "Mulai scan" window closed by the gate keeper before a tag came."""
    lane = _lane(svc, lane_id)
    return await _answer(lane, lane.cancel_scan())


@router.post("/{lane_id}/leave")
async def leave(lane_id: str, svc: Svc) -> LaneSnapshot:
    """The loop is clear again: the vehicle passed, or backed out (as the gate keeper sees it)."""
    lane = _lane(svc, lane_id)
    return await _answer(lane, lane.leave())


@router.post("/{lane_id}/reset")
async def reset(lane_id: str, svc: Svc) -> LaneSnapshot:
    """The gate keeper's Reset: a pass started by mistake ends and the lane is idle again."""
    lane = _lane(svc, lane_id)
    return await _answer(lane, lane.reset())


@router.post("/{lane_id}/skip-rest")
async def skip_rest(lane_id: str, body: SkipRestIn, svc: Svc) -> LaneSnapshot:
    """The gate keeper takes the tag of a truck that just passed at once, not after TAG_REST."""
    lane = _lane(svc, lane_id)
    return await _answer(lane, lane.skip_rest(body.plate))


@router.post("/{lane_id}/to-exit")
async def to_exit(
    lane_id: str,
    svc: Svc,
    x_staff_id: Annotated[uuid.UUID, Header()],  # the web proxy sets it from the session
) -> LaneSnapshot:
    """The truck lane IN took is leaving: on to the gate's lane OUT, whose snapshot is answered."""
    try:
        out = await _lane(svc, lane_id).to_exit(x_staff_id)
    except Refused as e:
        raise HTTPException(e.status, {"reason": e.reason}) from e
    return out.snapshot()


@router.post("/{lane_id}/exit-qty")
async def exit_qty(
    lane_id: str,
    body: ExitQtyIn,
    svc: Svc,
    x_staff_id: Annotated[uuid.UUID | None, Header()] = None,
) -> LaneSnapshot:
    """Lane OUT: the agent truck's filled cylinders (against its LO), or the skid tank's kg
    received (OQ #14), for the Good Issue / Good Received. With sop_exit the count is kept on
    the visit, with who counted."""
    lane = _lane(svc, lane_id)
    return await _answer(lane, lane.exit_qty(body.qty, x_staff_id))


@router.post("/{lane_id}/refresh")
async def refresh(lane_id: str, svc: Svc) -> LaneSnapshot:
    """Look again at what the lane waits for (a BAST, a verification, a GI, the facility), right
    after the tablet recorded it; the lane also looks by itself every few seconds."""
    lane = _lane(svc, lane_id)
    return await _answer(lane, lane.refresh())


@router.post("/{lane_id}/recheck")
async def recheck(lane_id: str, svc: Svc) -> LaneSnapshot:
    """Lane OUT: look at the visit again, once the unloading readings or the QC are recorded;
    after QTY_MISMATCH, count again."""
    lane = _lane(svc, lane_id)
    return await _answer(lane, lane.recheck())

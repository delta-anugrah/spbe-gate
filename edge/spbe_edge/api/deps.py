"""What the API handlers need, built once per process (or per test with fakes)."""

import asyncio
from dataclasses import dataclass, field
from pathlib import Path
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from spbe_edge.bus import Bus
from spbe_edge.clock import Clock, SystemClock
from spbe_edge.config import Settings
from spbe_edge.devices.anpr_cameras import AnprCameras
from spbe_edge.devices.base import FrameSource
from spbe_edge.devices.camera import CameraRegistry, CaptureSource
from spbe_edge.devices.esp32_bridge import Esp32Bridge
from spbe_edge.devices.esp32_traffic import Esp32Inbox
from spbe_edge.devices.finder import Finder
from spbe_edge.devices.io import LaneIo
from spbe_edge.devices.io_esp32 import Esp32HttpRelay
from spbe_edge.devices.io_modbus import ModbusTcpIoModule
from spbe_edge.devices.io_usb import UsbHidRelay
from spbe_edge.devices.printer import Printer, UsbLpPrinter
from spbe_edge.devices.pushed_source import PushedSource
from spbe_edge.devices.rfid_readers import RfidReaders
from spbe_edge.devices.speaker import GateSpeaker
from spbe_edge.foto_gate import FotoGate
from spbe_edge.orchestrator.controller import LaneController
from spbe_edge.pemeliharaan import Hold
from spbe_edge.vision.anpr.base import PlateDetector, PlateOcr
from spbe_edge.vision.anpr.capture import PlateCaptures
from spbe_edge.vision.anpr.service import AnprService
from spbe_edge.vision.face.base import FaceEngine
from spbe_edge.vision.face.drafts import FaceDrafts
from spbe_edge.vision.face.guide import Progress
from spbe_edge.vision.face.preview import FaceSeen

FINDER_STATE = "device-finder.json"  # the learned MACs, beside the evidence photos' folder


@dataclass(frozen=True)
class Services:
    cfg: Settings
    sessions: async_sessionmaker[AsyncSession]
    face: FaceEngine
    cameras: CameraRegistry
    face_key: bytes  # FACE_TEMPLATE_KEY; never logged
    anpr: tuple[PlateDetector, PlateOcr] | None = None  # None until `make models` fetched OCR
    plates: PlateCaptures = field(default_factory=PlateCaptures)  # last plate picture per source
    plate_reader: AnprService | None = None  # the lanes' plate read, once started (and models)
    rereading: set[str] = field(default_factory=set)  # lanes with a "Baca plat lagi" running
    face_drafts: FaceDrafts = field(default_factory=FaceDrafts)  # faces of crews not saved yet
    captures: dict[str, Progress] = field(default_factory=dict)  # guided enrollments, by lane
    seen: dict[str, tuple[float, FaceSeen]] = field(default_factory=dict)  # open previews, by lane
    bus: Bus = field(default_factory=Bus)
    printer: Printer = field(default_factory=UsbLpPrinter)  # the bon printer on USB
    clock: Clock = field(default_factory=SystemClock)
    lanes: dict[str, LaneController] = field(default_factory=dict)  # by lane id, once started
    tasks: list[asyncio.Task[None]] = field(default_factory=list)  # the lanes and their services
    speakers: list[GateSpeaker] = field(default_factory=list)  # one for every lane, once started
    io: dict[str, ModbusTcpIoModule | UsbHidRelay | Esp32HttpRelay] = field(
        default_factory=dict
    )  # by module id, once started
    lane_io: dict[str, LaneIo] = field(default_factory=dict)  # by lane id, a lane with a relay
    esp32_bridge: Esp32Bridge = field(default_factory=Esp32Bridge)  # off until a developer opens it
    esp32_inbox: Esp32Inbox = field(default_factory=Esp32Inbox)  # off until a developer opens it
    last_ok: dict[str, str] = field(default_factory=dict)  # "kind:code" -> last seen up by /health
    hold: Hold = field(
        default_factory=Hold
    )  # the updater's lane hold (POST /api/v1/maintenance-hold)
    finder: Finder = field(init=False)  # finds a device again by its MAC when its IP changed
    rfid: RfidReaders = field(init=False)  # the Reader RFID page's readers, run by start_lanes
    anpr_cameras: AnprCameras = field(init=False)  # the Kamera ANPR page's, run by start_lanes
    foto: FotoGate = field(init=False)  # the gate CCTV's photo per pass, for the cloud

    def __post_init__(self) -> None:
        object.__setattr__(self, "foto", FotoGate(self.cfg.cctv, self.sessions))
        folder = self.cfg.evidence.dir  # its parent is the edge's data folder on a PC SPBE
        finder = Finder(Path(folder).parent / FINDER_STATE if folder else None, self.clock)
        object.__setattr__(self, "finder", finder)
        readers = RfidReaders(self.sessions, self.bus, self.clock, finder=finder)
        object.__setattr__(self, "rfid", readers)
        cams = AnprCameras(self.sessions, self.face_key, self.cameras, finder)
        object.__setattr__(self, "anpr_cameras", cams)

    def device_states(self) -> dict[str, dict[str, bool]]:
        """kind -> code -> up, for /health and the device history (device_history.py)."""
        return {
            "cameras": {
                lane.id: _camera_ok(self.cameras.get(lane.face_camera))
                for lane in self.cfg.lanes
                if lane.face_camera is not None
            },
            "io": {mod_id: module.ok for mod_id, module in self.io.items()},  # all but sim
            # the running real readers; a sim reader is left out, so the light shows "simulasi"
            "rfid": {
                r.code: r.connected for r in self.rfid.status() if self.rfid.sim(r.code) is None
            },
            "anpr": self.anpr_cameras.health(),  # the Kamera ANPR page's cameras
        }


def _camera_ok(source: FrameSource) -> bool:
    if isinstance(source, PushedSource):  # frames come only while the tablet shows a face view
        return True
    if isinstance(source, CaptureSource):  # not latest(): that read would turn a webcam on
        return not source.failed
    return source.latest() is not None


def _services(request: Request) -> Services:
    services: Services = request.app.state.services
    return services


Svc = Annotated[Services, Depends(_services)]

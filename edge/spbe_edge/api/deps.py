"""What the API handlers need, built once per process (or per test with fakes)."""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Annotated, Any

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from spbe_edge.config import Settings
from spbe_edge.devices.camera import CameraRegistry
from spbe_edge.vision.anpr.base import PlateDetector, PlateOcr
from spbe_edge.vision.anpr.capture import PlateCaptures
from spbe_edge.vision.face.base import FaceEngine
from spbe_edge.vision.face.drafts import FaceDrafts


@dataclass(frozen=True)
class Services:
    cfg: Settings
    sessions: async_sessionmaker[AsyncSession]
    face: FaceEngine
    cameras: CameraRegistry
    face_key: bytes  # FACE_TEMPLATE_KEY; never logged
    anpr: tuple[PlateDetector, PlateOcr] | None = None  # None until `make models` fetched OCR
    plates: PlateCaptures = field(default_factory=PlateCaptures)  # last plate picture per source
    face_drafts: FaceDrafts = field(default_factory=FaceDrafts)  # faces of crews not saved yet
    lanes: dict[str, Any] = field(default_factory=dict)  # api.lanes.LaneService per lane, lazily
    data_dir: Path = Path("data")  # files the DB refers to: QC signatures (later frames/)


def _services(request: Request) -> Services:
    services: Services = request.app.state.services
    return services


Svc = Annotated[Services, Depends(_services)]

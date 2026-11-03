"""What the API handlers need, built once per process (or per test with fakes)."""

from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from spbe_edge.config import Settings
from spbe_edge.devices.camera import CameraRegistry
from spbe_edge.vision.face.base import FaceEngine


@dataclass(frozen=True)
class Services:
    cfg: Settings
    sessions: async_sessionmaker[AsyncSession]
    face: FaceEngine
    cameras: CameraRegistry
    face_key: bytes  # FACE_TEMPLATE_KEY; never logged

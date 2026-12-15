"""The plate cameras set on the Kamera ANPR page (ADR 0004): whether each answers, and its password,
which the web server passes on and the edge seals here, so the web app never holds the key."""

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select

from spbe_edge.api.deps import Svc
from spbe_edge.db.models import AnprCamera
from spbe_edge.devices.anpr_cameras import CameraStatus
from spbe_edge.devices.secrets import device_key, seal_secret

router = APIRouter()


class SecretIn(BaseModel):
    password: str = Field(min_length=1, max_length=128)


@router.get("/anpr/cameras")
async def anpr_cameras(svc: Svc) -> list[CameraStatus]:
    return svc.anpr_cameras.status()


# not under /anpr/, which the plate pages use: only the web server calls it
@router.put("/anpr-secrets/{code}", status_code=status.HTTP_204_NO_CONTENT)
async def set_password(code: str, body: SecretIn, svc: Svc) -> None:
    async with svc.sessions() as s:
        cam = await s.scalar(
            select(AnprCamera).where(AnprCamera.code == code, AnprCamera.deleted_at.is_(None))
        )
        if cam is None:
            raise HTTPException(404, {"reason": "UNKNOWN_CAMERA"})
        cam.password_enc = seal_secret(body.password, device_key(svc.face_key), cam.id)
        await s.commit()
    await svc.anpr_cameras.reload()

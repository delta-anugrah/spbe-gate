"""The RFID readers set on the Reader RFID page (SPEC-EDGE §3.3): what each read lately, for that
page and the Tag RFID page, and a tag put in front of a sim reader (dev, QA)."""

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field

from spbe_edge.api.deps import Svc
from spbe_edge.devices.rfid_readers import ReaderStatus

router = APIRouter()


class SimTagIn(BaseModel):
    epc: str = Field(pattern=r"^[0-9A-F]{8,64}$")
    antenna: int = Field(default=1, ge=1, le=16)
    rssi: float = Field(default=-50, ge=-100, le=0)


@router.get("/rfid/readers")
async def rfid_readers(svc: Svc) -> list[ReaderStatus]:
    """The running readers: connected or why not, and the tags of the last 30 s, latest first."""
    return svc.rfid.status()


@router.post("/rfid/readers/{code}/sim", status_code=status.HTTP_204_NO_CONTENT)
async def sim_tag(code: str, body: SimTagIn, svc: Svc) -> None:
    if (sim := svc.rfid.sim(code)) is None:
        raise HTTPException(404, {"reason": "NO_SIM_READER"})
    sim.inject(body.epc, body.antenna, body.rssi)

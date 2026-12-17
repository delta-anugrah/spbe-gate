"""Setelan Gate's "Tes suara" (SPEC-EDGE §4.5): one clip on the gate speaker. The web app lets only
a Developer in."""

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel

from spbe_edge.api.deps import Svc
from spbe_edge.api.lanes import start_lanes
from spbe_edge.devices.speaker import CLIPS

router = APIRouter()
KNOWN = frozenset(p.stem for p in CLIPS.glob("*.wav"))


class SpeakerTestIn(BaseModel):
    clip: str


@router.post("/speaker/test", status_code=status.HTTP_204_NO_CONTENT)
async def speaker_test(body: SpeakerTestIn, svc: Svc) -> None:
    """Queued behind the lanes' clips, so it never plays over one; 204 means queued, not heard."""
    if body.clip not in KNOWN:
        raise HTTPException(422, {"reason": "UNKNOWN_CLIP"})
    if svc.cfg.speaker.driver == "off":
        raise HTTPException(409, {"reason": "SPEAKER_OFF"})
    start_lanes(svc)
    svc.speakers[0].say(body.clip)

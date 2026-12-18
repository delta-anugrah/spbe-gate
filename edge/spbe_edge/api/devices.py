"""What the gate's devices push to the PC SPBE, past the web app's sign-in (it forwards the path
without a session, apps/web/src/server/access.ts): the ESP32 board's loop changes, checked by the
board's own X-Key (SPEC-EDGE §7)."""

from typing import Annotated

from fastapi import APIRouter, Header, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field

from spbe_edge.api.deps import Svc
from spbe_edge.devices.io_esp32 import Esp32HttpRelay

router = APIRouter()


class LoopEventIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    loop: int = Field(ge=1, le=8)
    detected: bool


@router.post("/devices/loop", status_code=status.HTTP_204_NO_CONTENT)
async def loop_event(
    body: LoopEventIn, svc: Svc, x_key: Annotated[str | None, Header()] = None
) -> None:
    """A loop's change, applied at once; the board's GET /loop every 5 s stays the source of truth,
    so a lost or repeated push heals by itself."""
    # ponytail: boards sharing a key all take the push; give each its own key for two boards
    boards = [
        m
        for m in svc.io.values()
        if isinstance(m, Esp32HttpRelay) and x_key is not None and m.accepts(x_key)
    ]
    if not boards:
        raise HTTPException(401, {"reason": "BAD_KEY"})
    wired = [b for b in boards if body.loop <= b.loops]
    if not wired:
        raise HTTPException(422, {"reason": "UNKNOWN_LOOP"})
    for board in wired:
        board.loop_event(body.loop, body.detected)

"""The pictures of failed face scans, for Perangkat's tab Wajah Gagal. Not under /face or /lanes,
which a gate keeper reads: the web app's access rules leave this path to a Developer alone."""

import asyncio

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from spbe_edge.api.deps import Svc
from spbe_edge.face_failures import FaceFailure, failure_path, failures

router = APIRouter()


@router.get("/face-failures")
async def list_failures(svc: Svc) -> list[FaceFailure]:
    return await asyncio.get_running_loop().run_in_executor(None, failures, svc.cfg.evidence)


@router.get("/face-failures/{name}.jpg")
async def failure_photo(name: str, svc: Svc) -> FileResponse:
    path = failure_path(svc.cfg.evidence, name)
    if path is None or not path.is_file():
        raise HTTPException(404, {"reason": "NO_PHOTO"})
    # never kept by the browser: the picture must be gone once the PC deletes it
    return FileResponse(path, media_type="image/jpeg", headers={"Cache-Control": "no-store"})

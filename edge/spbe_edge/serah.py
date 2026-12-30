"""The outbox API (`/v1/outbox`) for agen-lokasi, which posts the events to the bpt cloud
(SPEC-SYNC-BPT): `GET events`, `POST acks`, `POST resends`. Rows go out as stored: `kind` is the
table name, `payload` the contract data. The gate CCTV photos (foto_gate.py) beside them:
`GET photos`, `GET photos/{photo_id}` (the WebP), `POST photo-acks`. The gate events
(`site_events`, events.py) have their own `GET site-events`, `POST site-event-acks`,
`GET event-photos`, `GET event-photos/{photo_id}` and `POST event-photo-acks`. The failed
face scans' pictures (face_failures.py): `GET face-failures`, `GET face-failures/{id}`, `POST
face-failure-acks`.

Served on its own loopback port, never under the web's `/api` proxy: only a process on this PC can
reach it, and it still needs the bearer token. The agent never touches PostgreSQL. Rows are marked
by event_id, never by a seq range: a seq is taken at insert but committed later, so a row with a
lower seq can appear after higher ones were already handed over."""

import asyncio
import hmac
import logging
import os
import re
import uuid
from collections.abc import Callable, Sequence
from datetime import timedelta
from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, Depends, FastAPI, Header, HTTPException, Query, Request, Response
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import ColumnElement, func, select, update
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import InstrumentedAttribute

from spbe_edge import face_failures as ff
from spbe_edge.config import EvidenceConfig
from spbe_edge.db import models as m
from spbe_edge.sync import inbox_master
from spbe_edge.sync.inbox_dokumen import Halaman, has_nul, parse_items, terapkan

# Edge table names (agent maps them to jenis); five since 0004, crews (awak) again since 0028.
KINDS = frozenset({"visits", "overrides", "vehicles", "companies", "documents", "crews"})
MAX_BATCH = 500
MAX_PHOTOS = 50  # a page of gate photos; agen-lokasi posts each one on its own
MAX_EVENTS = 200  # a page unless asked for more; one batch of the cloud's kejadian.terima
PHOTO_GIVE_UP = timedelta(days=7)  # an unsent gate photo this old is dropped, with a log line
log = logging.getLogger(__name__)
MAX_INBOX_BYTES = 2 * 1024 * 1024
_HEX64 = re.compile(rb"[0-9a-f]{64}")
_BEARER = re.compile(r"Bearer ([0-9a-f]{64})")


class Tandai(BaseModel):
    event_ids: list[uuid.UUID] = Field(min_length=1, max_length=MAX_BATCH)


class TandaiFoto(BaseModel):
    photo_ids: list[uuid.UUID] = Field(min_length=1, max_length=MAX_BATCH)


class TandaiWajah(BaseModel):
    ids: list[str] = Field(min_length=1, max_length=MAX_BATCH)


class Ack(BaseModel):
    id: uuid.UUID
    revision: int = Field(ge=1, le=2**31 - 1)
    result: str = Field(min_length=1, max_length=100, pattern=r"^[^\x00]*$")  # the cloud's answer


class TandaiKejadian(BaseModel):
    acks: list[Ack] = Field(min_length=1, max_length=MAX_BATCH)


def _refuse(status: int, reason: str) -> HTTPException:
    return HTTPException(status_code=status, detail={"reason": reason})


def _delete(paths: list[str]) -> None:
    for p in paths:
        try:
            Path(p).unlink(missing_ok=True)
        except OSError as e:  # the others still go
            log.warning("a sent photo's file not deleted (%s)", type(e).__name__)


def _read_token(path: str | None) -> bytes:
    """The token file's content, or 503: no setting, unreadable, open to group/other, not 64 hex."""
    if not path:
        raise _refuse(503, "OUTBOX_TOKEN_FILE")
    try:
        with open(path, "rb") as f:
            mode = os.fstat(f.fileno()).st_mode  # on the open file: no swap between check and read
            data = f.read(1024).strip()
    except OSError:
        raise _refuse(503, "OUTBOX_TOKEN_FILE") from None
    group_other = mode & 0o077 if os.name != "nt" else 0  # Windows has no such mode bits
    if group_other or not _HEX64.fullmatch(data):
        raise _refuse(503, "OUTBOX_TOKEN_FILE")
    return data


Photos = type[m.GatePhoto] | type[m.EventPhoto]


async def _close_photos(
    sessions: async_sessionmaker[AsyncSession],
    table: Photos,
    which: ColumnElement[bool],
    *named: InstrumentedAttribute[uuid.UUID],
    given_up: str | None = None,
) -> Sequence[Any]:
    """Unsent photos matching `which`: marked sent, then their files deleted. `given_up`: the log
    line for each, of its `named` columns."""
    async with sessions() as s, s.begin():
        done = await s.execute(
            update(table)
            .where(table.sent_at.is_(None), which)
            .values(sent_at=func.now())
            .returning(table.path, *named)
        )
        rows = done.all()
    for r in rows if given_up else ():
        log.warning(given_up, *r[1:])
    await asyncio.to_thread(_delete, [r.path for r in rows])
    return rows


async def _webp(
    sessions: async_sessionmaker[AsyncSession], table: Photos, photo_id: uuid.UUID
) -> Response:
    async with sessions() as s:
        path = await s.scalar(
            select(table.path).where(table.photo_id == photo_id, table.sent_at.is_(None))
        )
    try:
        data = await asyncio.to_thread(Path(path).read_bytes) if path else None
    except OSError:
        data = None
    if data is None:
        raise _refuse(404, "PHOTO_NOT_FOUND")
    return Response(data, media_type="image/webp")


def bearer(token_file: str | None) -> Callable[..., None]:
    """A FastAPI dependency: the request carries agen-lokasi's serah-token as a bearer, else 401."""

    def authorize(authorization: Annotated[str | None, Header()] = None) -> None:
        expected = _read_token(token_file)  # on every request: a rotated token applies at once
        found = _BEARER.fullmatch(authorization or "")
        if not found or not hmac.compare_digest(found.group(1).encode(), expected):
            raise _refuse(401, "OUTBOX_TOKEN")

    return authorize


def create_serah_app(
    sessions: async_sessionmaker[AsyncSession], token_file: str | None, evidence: EvidenceConfig
) -> FastAPI:
    authorize = bearer(token_file)
    router = APIRouter(prefix="/v1/outbox", dependencies=[Depends(authorize)])

    @router.get("/events")
    async def events(
        limit: Annotated[int, Query(ge=1, le=MAX_BATCH)] = MAX_BATCH,
    ) -> dict[str, list[dict[str, Any]]]:
        async with sessions() as s:
            rows = await s.execute(
                select(m.Outbox.event_id, m.Outbox.seq, m.Outbox.kind, m.Outbox.payload)
                .where(m.Outbox.sent_at.is_(None))
                .order_by(m.Outbox.seq)
                .limit(limit)
            )
            baris = rows.all()
        if any(r.kind not in KINDS for r in baris):
            raise _refuse(503, "OUTBOX_KIND")  # a server bug: only the contract kinds are written
        return {
            "events": [
                {
                    "event_id": str(r.event_id),
                    "seq": r.seq,
                    "kind": r.kind,
                    "payload": r.payload,
                }
                for r in baris
            ]
        }

    @router.post("/acks")
    async def acks(body: Tandai) -> dict[str, int]:
        async with sessions() as s, s.begin():
            done = await s.scalars(
                update(m.Outbox)
                .where(m.Outbox.sent_at.is_(None), m.Outbox.event_id.in_(body.event_ids))
                .values(sent_at=func.now())
                .returning(m.Outbox.event_id)
            )
            return {"acknowledged": len(done.all())}

    @router.post("/resends", status_code=201)
    async def resends() -> dict[str, int]:
        """Every row of the contract tables enqueued again with new event_ids, for a new PC identity
        (re-activation, another SPBE code): the cloud never saw what the old identity sent."""
        async with sessions() as s, s.begin():
            before = await s.scalar(select(func.max(m.Outbox.seq)))
            await s.execute(select(func.outbox_isi_awal()))
            n = await s.scalar(select(func.count()).where(m.Outbox.seq > (before or 0)))
            return {"queued": n or 0}

    @router.get("/photos")
    async def photos(
        limit: Annotated[int, Query(ge=1, le=MAX_BATCH)] = MAX_PHOTOS,
    ) -> dict[str, list[dict[str, Any]]]:
        """The gate photos not yet acked, oldest first (foto_gate.py). One unsent for over
        PHOTO_GIVE_UP is given up first (marked sent, file deleted), so it never holds the head."""
        await _close_photos(
            sessions,
            m.GatePhoto,
            m.GatePhoto.created_at < func.now() - PHOTO_GIVE_UP,
            m.GatePhoto.photo_id,
            m.GatePhoto.visit_id,
            given_up="gate photo %s of visit %s unsent for 7 days: given up",
        )
        async with sessions() as s:
            rows = await s.scalars(
                select(m.GatePhoto)
                .where(m.GatePhoto.sent_at.is_(None))
                .order_by(m.GatePhoto.created_at, m.GatePhoto.photo_id)
                .limit(limit)
            )
            return {
                "photos": [
                    {
                        "photo_id": str(r.photo_id),
                        "visit_id": str(r.visit_id),
                        "jenis": r.jenis,
                        "sha256": r.sha256,
                        "size": r.size,
                    }
                    for r in rows
                ]
            }

    @router.get("/photos/{photo_id}")
    async def photo(photo_id: uuid.UUID) -> Response:
        return await _webp(sessions, m.GatePhoto, photo_id)

    @router.post("/photo-acks")
    async def photo_acks(body: TandaiFoto) -> dict[str, int]:
        """Marked sent, then its file deleted: the cloud holds it now."""
        which = m.GatePhoto.photo_id.in_(body.photo_ids)
        return {"acknowledged": len(await _close_photos(sessions, m.GatePhoto, which))}

    @router.get("/site-events")
    async def site_events(
        limit: Annotated[int, Query(ge=1, le=MAX_BATCH)] = MAX_EVENTS,
    ) -> dict[str, list[dict[str, Any]]]:
        """Unsent gate events as kejadian.terima's items, oldest first."""
        async with sessions() as s:
            rows = await s.scalars(
                select(m.SiteEvent)
                .where(m.SiteEvent.sent_at.is_(None))
                .order_by(m.SiteEvent.at, m.SiteEvent.id)
                .limit(limit)
            )
            return {
                "events": [
                    {
                        "id": str(r.id),
                        "revision": r.revision,
                        "code": r.code,
                        "at": r.at.isoformat(),
                        "until": r.until.isoformat() if r.until else None,
                        "lane": r.lane,
                        "visit_id": str(r.visit_id) if r.visit_id else None,
                        "data": r.data,
                    }
                    for r in rows
                ]
            }

    @router.post("/site-event-acks")
    async def site_event_acks(body: TandaiKejadian) -> dict[str, int]:
        """Sent, with the cloud's answer (a `tolak:` too, so it blocks nothing). A row rewritten
        since it was listed (higher revision) stays unsent, as does one answered `tunda`."""
        acked = 0
        async with sessions() as s, s.begin():
            for a in body.acks:
                if a.result.startswith("tunda"):
                    continue
                done = await s.scalar(
                    update(m.SiteEvent)
                    .where(
                        m.SiteEvent.id == a.id,
                        m.SiteEvent.revision == a.revision,
                        m.SiteEvent.sent_at.is_(None),
                    )
                    .values(sent_at=func.now(), result=a.result)
                    .returning(m.SiteEvent.id)
                )
                acked += done is not None
        return {"acked": acked}

    @router.get("/event-photos")
    async def event_photos(
        limit: Annotated[int, Query(ge=1, le=MAX_BATCH)] = MAX_PHOTOS,
    ) -> dict[str, list[dict[str, Any]]]:
        """Photos of events the cloud holds, oldest first. Given up first: a refused event's, and
        any unsent for PHOTO_GIVE_UP. A rewritten event's photos wait for its resend."""
        ep, ev = m.EventPhoto, m.SiteEvent
        refused = select(ev.id).where(ev.sent_at.is_not(None), ev.result.startswith("tolak"))
        for why, which in (
            ("of a refused event", ep.event_id.in_(refused)),
            ("unsent for 7 days", ep.created_at < func.now() - PHOTO_GIVE_UP),
        ):
            line = f"event photo %s of event %s {why}: given up"
            await _close_photos(sessions, ep, which, ep.photo_id, ep.event_id, given_up=line)
        async with sessions() as s:
            rows = await s.scalars(
                select(ep)
                .join(ev, ev.id == ep.event_id)
                .where(
                    ep.sent_at.is_(None), ev.sent_at.is_not(None), ~ev.result.startswith("tolak")
                )
                .order_by(ep.created_at, ep.photo_id)
                .limit(limit)
            )
            return {
                "photos": [
                    {
                        "photo_id": str(r.photo_id),
                        "event_id": str(r.event_id),
                        "kind": r.kind,
                        "sha256": r.sha256,
                        "size": r.size,
                    }
                    for r in rows
                ]
            }

    @router.get("/event-photos/{photo_id}")
    async def event_photo(photo_id: uuid.UUID) -> Response:
        return await _webp(sessions, m.EventPhoto, photo_id)

    @router.post("/event-photo-acks")
    async def event_photo_acks(body: TandaiFoto) -> dict[str, int]:
        which = m.EventPhoto.photo_id.in_(body.photo_ids)
        return {"acknowledged": len(await _close_photos(sessions, m.EventPhoto, which))}

    @router.get("/face-failures")
    async def face_failures() -> dict[str, list[dict[str, str | None]]]:
        """The pictures of failed face scans the cloud has not answered for, oldest first."""
        rows = await asyncio.to_thread(ff.unsent, evidence)
        return {
            "scans": [
                {
                    "id": f.id,
                    "at": f.ts.isoformat(),
                    "scan": f.scan,
                    "reason": f.reason,
                    "hint": f.hint,
                }
                for f in rows
            ]
        }

    @router.get("/face-failures/{name}")
    async def face_failure(name: str) -> Response:
        data = await asyncio.to_thread(ff.webp_of, evidence, name)
        if data is None:
            raise _refuse(404, "PHOTO_NOT_FOUND")
        return Response(data, media_type="image/webp")

    @router.post("/face-failure-acks")
    async def face_failure_acks(body: TandaiWajah) -> dict[str, int]:
        """The cloud has answered: not listed again. The picture stays its 7 days on the PC."""
        return {"acknowledged": await asyncio.to_thread(ff.mark_sent, evidence, body.ids)}

    inbox = APIRouter(prefix="/v1/inbox", dependencies=[Depends(authorize)])

    @inbox.post("/documents")
    async def documents(request: Request) -> dict[str, int]:
        """A page of SPA/LO pulled from the cloud. 200 `{diterima: N}` means all N were stored."""
        body = await request.body()
        if len(body) > MAX_INBOX_BYTES:
            raise _refuse(413, "INBOX_TOO_LARGE")
        try:
            page = Halaman.model_validate_json(body)
        except ValidationError:
            raise _refuse(400, "INBOX_BODY") from None
        items = parse_items(page.dokumen)
        try:
            async with sessions() as s, s.begin():
                await terapkan(s, items, page.waktu_server)
        except LookupError:
            raise _refuse(503, "INBOX_NO_SITE") from None
        except (IntegrityError, OperationalError):
            # a race with a gate write: rolled back, agen retries; other database errors stay 500
            raise _refuse(503, "INBOX_RETRY") from None
        return {"diterima": len(page.dokumen)}  # received, skipped bad items included

    @inbox.post("/master")
    async def master(request: Request) -> dict[str, dict[str, int]]:
        """A page of MOR master data pulled from the cloud; one bad row refuses the page (422),
        so the agent keeps its cursor and nothing half-applied lands."""
        body = await request.body()
        if len(body) > MAX_INBOX_BYTES:
            raise _refuse(413, "INBOX_TOO_LARGE")
        try:
            env = inbox_master.Amplop.model_validate_json(body)
        except ValidationError:
            raise _refuse(400, "INBOX_BODY") from None
        if env.jumlah() > inbox_master.MAX_ROWS:
            raise _refuse(400, "INBOX_BODY")
        try:
            if has_nul(env.model_dump()):
                raise ValueError("NUL character")
            page = inbox_master.Halaman.model_validate(env.model_dump())
        except (ValidationError, ValueError):
            raise _refuse(422, "INBOX_ROW") from None  # never echoes the row: names, plates
        try:
            async with sessions() as s, s.begin():
                await inbox_master.terapkan(s, page)
                if (on := inbox_master.daftar_tablet(env.setelan)) is not None:
                    await inbox_master.simpan_setelan(s, on)
        except LookupError:
            raise _refuse(503, "INBOX_NO_SITE") from None
        except (IntegrityError, OperationalError):
            raise _refuse(503, "INBOX_RETRY") from None
        jenis = ("perusahaan", "kendaraan", "awak", "tag")
        return {"diterima": {j: len(getattr(page, j)) for j in jenis}}

    app = FastAPI(title="SPBE Gate serah", docs_url=None, redoc_url=None, openapi_url=None)
    app.include_router(router)
    app.include_router(inbox)
    return app

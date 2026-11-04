"""SPA/LO (and DO/SPP/BPPK) documents over the edge API, on the seeded DB: a document entered here
must be the one the gate finds for the vehicle (repo.active_documents)."""

from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx
import pytest
from helpers import Scripted
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from spbe_edge.api.app import create_app
from spbe_edge.api.deps import Services
from spbe_edge.config import load_config
from spbe_edge.db import repo
from spbe_edge.db.models import Vehicle
from spbe_edge.devices.camera import CameraRegistry

CFG = load_config(Path(__file__).parents[1] / "config.example.yaml")
Sessions = async_sessionmaker[AsyncSession]
NOW = datetime.now(UTC)
VALID = {
    "valid_from": (NOW - timedelta(hours=1)).isoformat(),
    "valid_to": (NOW + timedelta(days=1)).isoformat(),
}
SPA: dict[str, Any] = {
    "type": "SPA",
    "number": "spa-2026-000200",
    "vehicle_plate": "b 9124 kxa",
    "qty": 15000,
    "product": "LPG_BULK",
    **VALID,
}
LO: dict[str, Any] = {
    "type": "LO",
    "number": "LO-2026-000500",
    "company_code": "AGT-001",
    "qty": 280,
    "product": "LPG_3KG",
    **VALID,
}


@pytest.fixture
async def http(db: Sessions) -> AsyncIterator[httpx.AsyncClient]:
    svc = Services(
        cfg=CFG,
        sessions=db,
        face=Scripted({}).engine(),
        cameras=CameraRegistry(),
        face_key=bytes(32),
    )
    transport = httpx.ASGITransport(app=create_app(svc, tablet_dir=None))
    async with httpx.AsyncClient(transport=transport, base_url="http://edge") as c:
        yield c


async def gate_finds(db: Sessions, plate_key: str) -> list[str]:
    """The numbers of the documents the gate would offer for this vehicle now."""
    async with db() as s:
        site = await repo.site_by_code(s, CFG.site.code)
        vehicle = await s.scalar(select(Vehicle).where(Vehicle.plate_key == plate_key))
        assert site is not None and vehicle is not None
        now = datetime.now(UTC)
        docs = await repo.active_documents(s, site_id=site.id, vehicle=vehicle, now=now)
        return [d.number for d in docs]


async def test_lists_the_seeded_spa_and_lo(http: httpx.AsyncClient) -> None:
    docs: list[dict[str, Any]] = (await http.get("/api/documents")).json()
    spa = next(d for d in docs if d["number"] == "SPA-2026-000123")
    lo = next(d for d in docs if d["number"] == "LO-2026-000456")

    assert (spa["type"], spa["company_code"], spa["vehicle_plate"]) == (
        "SPA",
        "TRP-001",
        "B 9123 KXA",
    )
    assert (spa["qty"], spa["uom"], spa["product"], spa["status"]) == (
        15000,
        "KG",
        "LPG_BULK",
        "OPEN",
    )
    assert (lo["company_code"], lo["vehicle_plate"], lo["qty"], lo["uom"]) == (
        "AGT-001",
        None,
        560,
        "CYL",
    )


async def test_an_spa_belongs_to_its_skid_tank_and_the_gate_finds_it(
    http: httpx.AsyncClient, db: Sessions
) -> None:
    r = await http.post("/api/documents", json=SPA)

    assert r.status_code == 201
    doc = r.json()
    assert (doc["number"], doc["vehicle_plate"], doc["company_code"]) == (
        "SPA-2026-000200",  # stored as printed on the document, upper case
        "B 9124 KXA",
        "TRP-001",  # the skid tank's own transporter
    )
    assert (doc["uom"], doc["status"]) == ("KG", "OPEN")
    assert await gate_finds(db, "B9124KXA") == ["SPA-2026-000200"]


async def test_an_lo_is_the_agents_and_any_of_its_trucks_can_use_it(
    http: httpx.AsyncClient, db: Sessions
) -> None:
    r = await http.post("/api/documents", json=LO)

    assert r.status_code == 201
    assert (r.json()["uom"], r.json()["vehicle_plate"]) == ("CYL", None)
    assert "LO-2026-000500" in await gate_finds(db, "D8123ABC")
    assert "LO-2026-000500" in await gate_finds(db, "D8124ABC")


@pytest.mark.parametrize(
    ("body", "code", "reason"),
    [
        (SPA | {"vehicle_plate": "D 8123 ABC"}, 422, "SPA_NEEDS_SKID_TANK"),  # an agent truck
        (SPA | {"vehicle_plate": None}, 422, "SPA_NEEDS_SKID_TANK"),
        (SPA | {"product": "LPG_3KG"}, 422, "PRODUCT_MISMATCH"),  # a skid tank carries bulk LPG
        (SPA | {"vehicle_plate": "N 1 XX"}, 422, "UNKNOWN_VEHICLE"),
        (LO | {"company_code": "TRP-001"}, 422, "LO_NEEDS_AGENT"),  # a transporter
        (LO | {"product": "LPG_BULK"}, 422, "PRODUCT_MISMATCH"),  # an LO counts cylinders
        (LO | {"vehicle_plate": "B 9123 KXA"}, 422, "VEHICLE_COMPANY_MISMATCH"),  # TRP-001's
        (LO | {"company_code": "XXX-999"}, 422, "UNKNOWN_COMPANY"),
        (LO | {"valid_to": (NOW - timedelta(days=1)).isoformat()}, 422, "BAD_VALIDITY"),
        (SPA | {"number": "SPA-2026-000123"}, 409, "DOCUMENT_TAKEN"),  # the seeded SPA
    ],
)
async def test_rejects_a_document_the_gate_could_not_match(
    http: httpx.AsyncClient, body: dict[str, Any], code: int, reason: str
) -> None:
    r = await http.post("/api/documents", json=body)

    assert (r.status_code, r.json()["detail"]["reason"]) == (code, reason)


async def test_a_cancelled_document_no_longer_opens_the_gate(
    http: httpx.AsyncClient, db: Sessions
) -> None:
    docs: list[dict[str, Any]] = (await http.get("/api/documents")).json()
    seeded = next(d for d in docs if d["number"] == "SPA-2026-000123")

    cancelled = await http.post(f"/api/documents/{seeded['id']}/cancel")
    again = await http.post(f"/api/documents/{seeded['id']}/cancel")

    assert cancelled.status_code == 200 and cancelled.json()["status"] == "CANCELLED"
    assert await gate_finds(db, "B9123KXA") == []
    assert (again.status_code, again.json()["detail"]["reason"]) == (409, "DOCUMENT_NOT_OPEN")

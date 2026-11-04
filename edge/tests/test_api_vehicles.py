"""Vehicles and their RFID tags over the edge API, on the seeded DB: what is registered here must be
what the gate finds again, by plate (ANPR) and by tag (RFID)."""

from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import httpx
import pytest
from helpers import Scripted
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from spbe_edge.api.app import create_app
from spbe_edge.api.deps import Services
from spbe_edge.config import load_config
from spbe_edge.db import repo
from spbe_edge.devices.camera import CameraRegistry

CFG = load_config(Path(__file__).parents[1] / "config.example.yaml")
Sessions = async_sessionmaker[AsyncSession]
SEED_TAG = "E28011700000020A1B2C3D01"  # B 9123 KXA's tag in the seed
NEW_TAG = "E28011700000020A1B2C3D99"
NEW = {"plate": "n 8764bi", "type": "SKID_TANK", "company_code": "TRP-001"}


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


async def vehicle(http: httpx.AsyncClient, plate: str) -> dict[str, Any]:
    vehicles: list[dict[str, Any]] = (await http.get("/api/vehicles")).json()
    found = [v for v in vehicles if v["plate"] == plate]
    assert len(found) == 1, plate
    return found[0]


async def resolves(
    db: Sessions, *, plate_key: str | None = None, epc: str | None = None
) -> str | None:
    """The plate of the vehicle the gate would find, or None."""
    async with db() as s:
        if plate_key is not None:
            v = await repo.vehicle_by_plate_key(s, plate_key)
        else:
            assert epc is not None
            v = await repo.vehicle_by_epc(s, epc)
        return v.plate_display if v else None


async def test_lists_vehicles_with_their_rfid_tags(http: httpx.AsyncClient) -> None:
    v = await vehicle(http, "B 9123 KXA")

    assert len((await http.get("/api/vehicles")).json()) == 4
    assert (v["type"], v["company_code"], v["status"]) == ("SKID_TANK", "TRP-001", "ACTIVE")
    assert v["tags"] == [{"epc": SEED_TAG, "status": "ACTIVE"}]


async def test_a_registered_vehicle_is_found_by_its_plate_and_its_tag(
    http: httpx.AsyncClient, db: Sessions
) -> None:
    r = await http.post("/api/vehicles", json=NEW | {"epc": "e2 80 11 70 00 00 02 0a 1b 2c 3d 99"})

    assert r.status_code == 201
    assert (r.json()["plate"], r.json()["plate_key"]) == (
        "N 8764 BI",
        "N8764BI",
    )  # as ANPR reads it
    assert r.json()["tags"] == [{"epc": NEW_TAG, "status": "ACTIVE"}]
    assert await resolves(db, plate_key="N8764BI") == "N 8764 BI"
    assert await resolves(db, epc=NEW_TAG) == "N 8764 BI"


@pytest.mark.parametrize(
    ("change", "code", "reason"),
    [
        ({"plate": "XYZ"}, 422, "BAD_PLATE"),
        ({"company_code": "AGT-001"}, 422, "COMPANY_TYPE_MISMATCH"),  # a skid tank of an agent
        ({"plate": "b9123kxa"}, 409, "PLATE_TAKEN"),
        ({"epc": "ZZ12"}, 422, "BAD_EPC"),
        ({"epc": SEED_TAG}, 409, "EPC_TAKEN"),  # B 9123 KXA's tag
    ],
)
async def test_rejects_what_the_gate_could_not_use(
    http: httpx.AsyncClient, change: dict[str, str], code: int, reason: str
) -> None:
    r = await http.post("/api/vehicles", json=NEW | change)

    assert (r.status_code, r.json()["detail"]["reason"]) == (code, reason)


async def test_a_new_tag_revokes_the_old_one(http: httpx.AsyncClient, db: Sessions) -> None:
    v = await vehicle(http, "B 9123 KXA")

    r = await http.put(f"/api/vehicles/{v['id']}/tag", json={"epc": NEW_TAG})

    assert r.status_code == 200
    assert sorted((t["epc"], t["status"]) for t in r.json()["tags"]) == [
        (SEED_TAG, "REVOKED"),
        (NEW_TAG, "ACTIVE"),
    ]
    assert await resolves(db, epc=SEED_TAG) is None  # a lost tag no longer opens the gate
    assert await resolves(db, epc=NEW_TAG) == "B 9123 KXA"


async def test_a_deleted_vehicle_frees_its_plate_and_tag(
    http: httpx.AsyncClient, db: Sessions
) -> None:
    v = await vehicle(http, "B 9123 KXA")

    deleted = await http.delete(f"/api/vehicles/{v['id']}")
    after = [x["plate"] for x in (await http.get("/api/vehicles")).json()]
    tag_after_delete = await resolves(db, epc=SEED_TAG)
    again = await http.post(
        "/api/vehicles",
        json={
            "plate": "B 9123 KXA",
            "type": "SKID_TANK",
            "company_code": "TRP-001",
            "epc": SEED_TAG,
        },
    )

    assert deleted.status_code == 204 and "B 9123 KXA" not in after
    assert tag_after_delete is None
    assert again.status_code == 201 and again.json()["tags"] == [
        {"epc": SEED_TAG, "status": "ACTIVE"}
    ]
    assert await resolves(db, plate_key="B9123KXA") == "B 9123 KXA"

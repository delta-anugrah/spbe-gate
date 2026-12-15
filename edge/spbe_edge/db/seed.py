"""Seed loader (tests/fixtures/seed_basic.yaml). Ids are uuid5 of natural keys, so loading again
updates the same rows (idempotent). Each crew gets dummy face templates: random unit vectors,
deterministic per crew, encrypted like real ones."""

import asyncio
import random
import uuid
from array import array
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import yaml
from sqlalchemy.ext.asyncio import AsyncSession

from spbe_edge.db import models as m
from spbe_edge.vision.anpr.plate_rules import normalize
from spbe_edge.vision.face.crypto import encrypt_template
from spbe_edge.vision.face.sface import SFace

NAMESPACE = uuid.UUID("6f1e2a52-5b7d-4c55-9d38-2f3f0c9b8a11")
DUMMY_TEMPLATES = 2


def seed_id(*parts: str) -> uuid.UUID:
    return uuid.uuid5(NAMESPACE, "/".join(parts))


def _ts(value: str | None) -> datetime | None:
    return datetime.fromisoformat(value) if value else None


def _dummy_embedding(seed: str) -> bytes:
    rng = random.Random(seed)
    v = [rng.gauss(0.0, 1.0) for _ in range(SFace.dim)]
    norm = sum(x * x for x in v) ** 0.5
    return array("f", (x / norm for x in v)).tobytes()


async def load_seed_file(
    s: AsyncSession, path: Path, *, face_key: bytes, dummy_faces: bool = True
) -> None:
    text = await asyncio.to_thread(path.read_text, encoding="utf-8")
    await load_seed(s, yaml.safe_load(text), face_key=face_key, dummy_faces=dummy_faces)


async def load_seed(
    s: AsyncSession, data: dict[str, Any], *, face_key: bytes, dummy_faces: bool = True
) -> None:
    """dummy_faces=False for a demo, where crews get their real faces enrolled."""
    site = await s.merge(m.Site(id=seed_id("site", data["site"]["code"]), **data["site"]))
    for lane in data["lanes"]:
        await s.merge(m.Lane(id=seed_id("lane", site.code, lane["code"]), site_id=site.id, **lane))

    companies: dict[str, uuid.UUID] = {}
    for c in data["companies"]:
        companies[c["code"]] = (await s.merge(m.Company(id=seed_id("company", c["code"]), **c))).id
        link_id = seed_id("site-company", site.code, c["code"])
        await s.merge(
            m.SiteCompanyLink(id=link_id, site_id=site.id, company_id=companies[c["code"]])
        )

    vehicles: dict[str, uuid.UUID] = {}
    for v in data["vehicles"]:
        plate = normalize(v["plate"])
        if plate is None:
            raise ValueError(f"seed vehicle has no valid plate: {v['plate']!r}")
        vehicle = m.Vehicle(
            id=seed_id("vehicle", plate.key),
            plate_display=plate.display,
            plate_key=plate.key,
            type=v["type"],
            company_id=companies[v["company"]],
            capacity_kg=v.get("capacity_kg"),
            capacity_cylinders=v.get("capacity_cylinders"),
        )
        vehicles[v["plate"]] = (await s.merge(vehicle)).id
        await s.merge(
            m.RfidTag(id=seed_id("tag", v["epc"]), epc=v["epc"], vehicle_id=vehicles[v["plate"]])
        )

    for c in data["crews"]:
        crew = m.Crew(
            id=seed_id("crew", c["code"]),
            code=c["code"],
            name=c["name"],
            role=c["role"],
            company_id=companies[c["company"]],
            consent_at=_ts(c.get("consent_at")),
        )
        crew = await s.merge(crew)
        for plate_text in c.get("vehicles", []):
            link_id = seed_id("crew-vehicle", crew.code, plate_text)
            await s.merge(
                m.CrewVehicleLink(id=link_id, crew_id=crew.id, vehicle_id=vehicles[plate_text])
            )
        for i in range(DUMMY_TEMPLATES if dummy_faces else 0):
            blob = encrypt_template(_dummy_embedding(f"{crew.code}/{i}"), face_key, crew.id)
            template = m.FaceTemplate(
                id=seed_id("face", crew.code, str(i)),
                crew_id=crew.id,
                model_name=SFace.name,
                embedding_enc=blob,
                quality=1.0,
            )
            await s.merge(template)

    for d in data["documents"]:
        doc = m.Document(
            id=seed_id("document", d["type"], d["number"]),
            type=d["type"],
            number=d["number"],
            site_id=site.id,
            company_id=companies[d["company"]],
            vehicle_id=vehicles[d["vehicle"]] if d.get("vehicle") else None,
            qty=Decimal(str(d["qty"])),
            uom=d["uom"],
            product=d["product"],
            valid_from=_ts(d["valid_from"]),
            valid_to=_ts(d["valid_to"]),
            reason=d["reason"],  # a gate-made row needs one (ck_documents_gate_reason)
        )
        await s.merge(doc)

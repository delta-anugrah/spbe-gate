"""Face templates as a check needs them (SPEC-EDGE §6.3): decrypted, for the active embedder, only
of active crews who gave consent (UU 27/2022 PDP). Nothing about a face is logged."""

import uuid
from collections.abc import Sequence

import numpy as np
from cryptography.exceptions import InvalidTag
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from spbe_edge.db.models import Crew, FaceTemplate
from spbe_edge.vision.face.base import Embedding
from spbe_edge.vision.face.crypto import decrypt_template


class TemplateKeyMismatch(Exception):
    """FACE_TEMPLATE_KEY does not open a stored template: a wrong key, or a tampered row."""


async def load_templates(
    s: AsyncSession,
    model_name: str,
    key: bytes,
    crew_ids: Sequence[uuid.UUID] | None,
    *,
    inactive: bool = False,
) -> dict[str, list[Embedding]]:
    """Per crew id (text), the embeddings of crew_ids, or of every crew when None; `inactive`:
    switched-off crews too (registration must know their faces, the gate must not)."""
    q = (
        select(FaceTemplate)
        .join(Crew, Crew.id == FaceTemplate.crew_id)
        .where(
            FaceTemplate.model_name == model_name,
            FaceTemplate.deleted_at.is_(None),
            Crew.deleted_at.is_(None),
            Crew.consent_at.is_not(None),
        )
    )
    if not inactive:
        q = q.where(Crew.status == "ACTIVE")
    if crew_ids is not None:
        q = q.where(FaceTemplate.crew_id.in_(crew_ids))
    out: dict[str, list[Embedding]] = {}
    for t in await s.scalars(q):
        try:
            plain = decrypt_template(t.embedding_enc, key, t.crew_id)
        except InvalidTag as e:
            raise TemplateKeyMismatch from e
        out.setdefault(str(t.crew_id), []).append(np.frombuffer(plain, np.float32))
    return out

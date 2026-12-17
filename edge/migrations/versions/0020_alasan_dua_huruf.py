"""reason minimum 2: documents gate_reason check asks 2 characters instead of 10

Revision ID: 0020
Revises: 0019
Create Date: 2026-12-17 15:00:00

Every typed reason now needs at least 2 characters (Abel 2026-12-17; the cloud asks the same).
The upgrade only loosens the check, so every stored row passes. Downgrade puts back the 0013
check of 10 as NOT VALID: GATE rows saved meanwhile with a 2-9 character reason stay as they
are, and new writes are held to 10 again.
"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0020"
down_revision: str | Sequence[str] | None = "0019"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

NAME = "ck_documents_gate_reason"


def _check(n: int) -> str:
    return f"source <> 'GATE' OR (reason IS NOT NULL AND char_length(btrim(reason)) >= {n})"


def upgrade() -> None:
    op.drop_constraint(op.f(NAME), "documents", type_="check")
    op.create_check_constraint(op.f(NAME), "documents", _check(2))


def downgrade() -> None:
    op.drop_constraint(op.f(NAME), "documents", type_="check")
    op.execute(f"ALTER TABLE documents ADD CONSTRAINT {NAME} CHECK ({_check(10)}) NOT VALID")

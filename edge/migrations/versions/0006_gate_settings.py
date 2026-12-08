"""gate_settings: the Developer's switches for the optional gate checks

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-07 12:00:00

The gate focuses on who passes and when. The checks beyond that (documents, the seal and
cylinder count on the checklist, the exit check of unloading, QC and quantity, the KIR date) stay
in the code behind a switch each; a missing row reads as off. Not a contract table: no outbox
trigger.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0006"
down_revision: str | Sequence[str] | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "gate_settings",
        sa.Column("key", sa.Text(), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("updated_by", sa.Uuid(), nullable=True),
        sa.CheckConstraint(
            "key IN ('doc_check', 'cargo_check', 'exit_check', 'kir_check', 'live_gate')",
            name=op.f("ck_gate_settings_key"),
        ),
        sa.PrimaryKeyConstraint("key", name=op.f("pk_gate_settings")),
    )


def downgrade() -> None:
    op.drop_table("gate_settings")

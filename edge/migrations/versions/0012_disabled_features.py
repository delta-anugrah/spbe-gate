"""disabled_features: the pages a Developer switched off on Setelan Gate

Revision ID: 0012
Revises: 0011
Create Date: 2026-12-15 21:00:00

A row means the feature (a code of the web app's features.ts) is off: its page and the APIs only it
covers are refused to every role but DEVELOPER. No row: on. Not a contract table: no outbox trigger.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0012"
down_revision: str | Sequence[str] | None = "0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "disabled_features",
        sa.Column("feature", sa.Text(), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("updated_by", sa.Uuid(), nullable=True),
        sa.PrimaryKeyConstraint("feature", name=op.f("pk_disabled_features")),
    )


def downgrade() -> None:
    op.drop_table("disabled_features")

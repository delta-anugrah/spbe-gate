"""gate_settings: tag_check is on by default (Abel 2026-12-14: a swapped RFID tag always holds)

A row a Developer already saved is kept, so a site that switched it off stays off.

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-14 00:20:00
"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0009"
down_revision: str | Sequence[str] | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        "INSERT INTO gate_settings (key, enabled) VALUES ('tag_check', true) "
        "ON CONFLICT (key) DO NOTHING"
    )


def downgrade() -> None:
    # only the row this migration wrote: a Developer's save carries updated_by
    op.execute("DELETE FROM gate_settings WHERE key = 'tag_check' AND updated_by IS NULL")

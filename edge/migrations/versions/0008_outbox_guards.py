"""outbox guards (TODO T-40): no hard delete, only contract kinds unsent, STABLE label

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-13 16:00:00

- A DELETE on one of the five contract tables is refused: rows go away by `deleted_at` (an UPDATE,
  which the outbox records); a hard delete would vanish from the cloud's view without a trace.
  The trigger is per statement, so even a DELETE matching no row fails; TRUNCATE (tests only) is
  not a DELETE.
- An unsent outbox row must be one of the five kinds, so a wrong kind fails at write time instead
  of making `GET /v1/outbox/events` answer 503 `OUTBOX_KIND` for every row behind it. Rows of the
  kinds retired in 0004 were marked sent there and stay.
- `outbox_waktu` is STABLE, not IMMUTABLE: `to_char` is STABLE.
"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0008"
down_revision: str | Sequence[str] | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

KIRIM = ("companies", "vehicles", "documents", "visits", "overrides")
KINDS = ", ".join(f"'{k}'" for k in KIRIM)


def upgrade() -> None:
    op.execute("ALTER FUNCTION outbox_waktu(timestamptz) STABLE")
    op.execute("""
CREATE FUNCTION outbox_tolak_hapus() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  RAISE EXCEPTION 'hard delete on % refused: set deleted_at instead', TG_TABLE_NAME
    USING ERRCODE = 'restrict_violation';
END $$""")
    for table in KIRIM:
        op.execute(
            f"CREATE TRIGGER outbox_hapus BEFORE DELETE ON {table} "
            "FOR EACH STATEMENT EXECUTE FUNCTION outbox_tolak_hapus()"
        )
    op.create_check_constraint(
        op.f("ck_outbox_unsent_kind"), "outbox", f"sent_at IS NOT NULL OR kind IN ({KINDS})"
    )


def downgrade() -> None:
    op.drop_constraint(op.f("ck_outbox_unsent_kind"), "outbox", type_="check")
    for table in KIRIM:
        op.execute(f"DROP TRIGGER outbox_hapus ON {table}")
    op.execute("DROP FUNCTION outbox_tolak_hapus()")
    op.execute("ALTER FUNCTION outbox_waktu(timestamptz) IMMUTABLE")

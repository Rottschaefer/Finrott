"""Add series_id, effective_from, and effective_until to fixed_transactions.

Revision ID: 0001_fixed_tx_validity
Revises:
Create Date: 2026-12-17 09:30:00.000000

"""
from datetime import UTC, date, datetime
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlmodel import SQLModel

import app.models  # noqa: F401 - ensure all SQLModel tables exist in metadata

# revision identifiers, used by Alembic.
revision: str = "0001_fixed_tx_validity"
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

INDEX_DEFS = (
    ("ix_fixed_transactions_series_id", "series_id"),
    ("ix_fixed_transactions_effective_from", "effective_from"),
    ("ix_fixed_transactions_effective_until", "effective_until"),
)


def _parse_month_start(raw_date: str | None, fallback_created_at: object) -> date:
    if isinstance(raw_date, str):
        cleaned = raw_date.strip()
        if cleaned:
            if cleaned.endswith("Z"):
                cleaned = cleaned[:-1]
            # Support YYYY-MM directly as well as YYYY-MM-DD / ISO datetimes
            if len(cleaned) == 7 and cleaned[4] == "-":
                try:
                    year_part, month_part = cleaned.split("-")
                    return date(int(year_part), int(month_part), 1)
                except ValueError:
                    pass
            try:
                dt = datetime.fromisoformat(cleaned)
                return date(dt.year, dt.month, 1)
            except ValueError:
                try:
                    parsed = date.fromisoformat(cleaned[:10])
                    return date(parsed.year, parsed.month, 1)
                except ValueError:
                    pass

    if isinstance(fallback_created_at, datetime):
        return date(fallback_created_at.year, fallback_created_at.month, 1)
    if isinstance(fallback_created_at, date):
        return date(fallback_created_at.year, fallback_created_at.month, 1)
    if isinstance(fallback_created_at, str) and fallback_created_at.strip():
        try:
            dt = datetime.fromisoformat(fallback_created_at.strip().rstrip("Z"))
            return date(dt.year, dt.month, 1)
        except ValueError:
            pass

    now = datetime.now(UTC)
    return date(now.year, now.month, 1)


def upgrade() -> None:
    """Add validity columns/indexes idempotently and backfill legacy fixed_transactions."""
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    if "fixed_transactions" not in inspector.get_table_names():
        SQLModel.metadata.create_all(bind)
        inspector = sa.inspect(bind)

    existing_cols = {col["name"] for col in inspector.get_columns("fixed_transactions")}
    with op.batch_alter_table("fixed_transactions") as batch_op:
        if "series_id" not in existing_cols:
            batch_op.add_column(sa.Column("series_id", sa.String(), nullable=True))
        if "effective_from" not in existing_cols:
            batch_op.add_column(sa.Column("effective_from", sa.Date(), nullable=True))
        if "effective_until" not in existing_cols:
            batch_op.add_column(sa.Column("effective_until", sa.Date(), nullable=True))

    inspector = sa.inspect(bind)
    existing_indexes = {idx["name"] for idx in inspector.get_indexes("fixed_transactions")}
    for index_name, col_name in INDEX_DEFS:
        if index_name not in existing_indexes:
            op.create_index(index_name, "fixed_transactions", [col_name], unique=False)

    fixed_table = sa.table(
        "fixed_transactions",
        sa.column("id", sa.Integer),
        sa.column("date", sa.String),
        sa.column("created_at", sa.DateTime),
        sa.column("series_id", sa.String),
        sa.column("effective_from", sa.Date),
    )

    rows = bind.execute(
        sa.select(
            fixed_table.c.id,
            fixed_table.c.date,
            fixed_table.c.created_at,
            fixed_table.c.series_id,
            fixed_table.c.effective_from,
        ).where(
            sa.or_(
                fixed_table.c.series_id.is_(None),
                fixed_table.c.effective_from.is_(None),
            )
        )
    ).fetchall()

    for row in rows:
        updates: dict[str, object] = {}
        if not row.series_id or not str(row.series_id).strip():
            updates["series_id"] = f"legacy-{row.id}"
        if row.effective_from is None:
            updates["effective_from"] = _parse_month_start(row.date, row.created_at)
        if updates:
            bind.execute(
                fixed_table.update()
                .where(fixed_table.c.id == row.id)
                .values(**updates)
            )


def downgrade() -> None:
    """Drop validity indexes and columns from fixed_transactions."""
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    if "fixed_transactions" not in inspector.get_table_names():
        return

    existing_indexes = {idx["name"] for idx in inspector.get_indexes("fixed_transactions")}
    for index_name, _ in INDEX_DEFS:
        if index_name in existing_indexes:
            op.drop_index(index_name, table_name="fixed_transactions")

    existing_cols = {col["name"] for col in inspector.get_columns("fixed_transactions")}
    with op.batch_alter_table("fixed_transactions") as batch_op:
        if "effective_until" in existing_cols:
            batch_op.drop_column("effective_until")
        if "effective_from" in existing_cols:
            batch_op.drop_column("effective_from")
        if "series_id" in existing_cols:
            batch_op.drop_column("series_id")

"""Normalize legacy user_id columns to INTEGER, add physical FKs, and drop dead Rails tables.

Revision ID: 0005_user_id_and_fks
Revises: 0004_account_customization
Create Date: 2026-12-25 22:00:00.000000

Note:
    Legacy Rails tables (`items`, `schema_migrations`, `ar_internal_metadata`) are dropped
    in `upgrade()` and intentionally not recreated in `downgrade()`.
"""
from collections import defaultdict
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "0005_user_id_and_fks"
down_revision: Union[str, Sequence[str], None] = "0004_account_customization"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

LEGACY_RAILS_TABLES: tuple[str, ...] = (
    "items",
    "schema_migrations",
    "ar_internal_metadata",
)

LEGACY_STR_USER_ID_TABLES: tuple[str, ...] = (
    "transactions",
    "fixed_transactions",
)

# (table_name, fk_name, local_col, ref_table, ref_col, ondelete)
FOREIGN_KEY_SPECS: tuple[tuple[str, str, str, str, str, str], ...] = (
    ("accounts", "fk_accounts_user_id_users", "user_id", "users", "id", "CASCADE"),
    ("accounts", "fk_accounts_bank_id_banks", "bank_id", "banks", "id", "SET NULL"),
    ("credit_cards", "fk_credit_cards_user_id_users", "user_id", "users", "id", "CASCADE"),
    ("credit_cards", "fk_credit_cards_bank_id_banks", "bank_id", "banks", "id", "SET NULL"),
    ("user_feature_flags", "fk_user_feature_flags_user_id_users", "user_id", "users", "id", "CASCADE"),
    ("pluggy_items", "fk_pluggy_items_user_id_users", "user_id", "users", "id", "CASCADE"),
    ("transactions", "fk_transactions_user_id_users", "user_id", "users", "id", "CASCADE"),
    ("fixed_transactions", "fk_fixed_transactions_user_id_users", "user_id", "users", "id", "CASCADE"),
)


def _is_integer_type(sa_type: object) -> bool:
    return isinstance(sa_type, sa.Integer) and not isinstance(sa_type, sa.Boolean)


def _find_matching_fk(
    existing_fks: list[dict],
    *,
    fk_name: str,
    local_col: str,
    ref_table: str,
) -> dict | None:
    for fk in existing_fks:
        if fk.get("name") == fk_name:
            return fk
        if fk.get("referred_table") == ref_table and fk.get("constrained_columns") == [local_col]:
            return fk
    return None


def upgrade() -> None:
    """Convert legacy user_id to INTEGER NOT NULL, add physical FKs, and drop dead Rails tables."""
    bind = op.get_bind()
    is_sqlite = bind.dialect.name == "sqlite"
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())

    # 1. Convert legacy VARCHAR user_id columns to INTEGER NOT NULL
    for table_name in LEGACY_STR_USER_ID_TABLES:
        if table_name not in existing_tables:
            continue
        columns = {col["name"]: col for col in inspector.get_columns(table_name)}
        user_id_col = columns.get("user_id")
        if user_id_col is None:
            continue
        if not _is_integer_type(user_id_col["type"]) or user_id_col.get("nullable", True):
            if is_sqlite:
                with op.batch_alter_table(table_name) as batch_op:
                    batch_op.alter_column(
                        "user_id",
                        existing_type=sa.String(),
                        type_=sa.Integer(),
                        nullable=False,
                    )
            else:
                op.alter_column(
                    table_name,
                    "user_id",
                    existing_type=sa.String(),
                    type_=sa.Integer(),
                    nullable=False,
                    postgresql_using="NULLIF(TRIM(user_id), '')::integer",
                )

    # 2. Add physical foreign keys (only when both source and target tables exist)
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())
    specs_by_table: dict[str, list[tuple[str, str, str, str, str]]] = defaultdict(list)
    for table_name, fk_name, local_col, ref_table, ref_col, ondelete in FOREIGN_KEY_SPECS:
        specs_by_table[table_name].append((fk_name, local_col, ref_table, ref_col, ondelete))

    for table_name, specs in specs_by_table.items():
        if table_name not in existing_tables:
            continue
        existing_fks = inspector.get_foreign_keys(table_name)
        to_add = [
            (fk_name, local_col, ref_table, ref_col, ondelete)
            for fk_name, local_col, ref_table, ref_col, ondelete in specs
            if ref_table in existing_tables
            and _find_matching_fk(
                existing_fks,
                fk_name=fk_name,
                local_col=local_col,
                ref_table=ref_table,
            )
            is None
        ]
        if not to_add:
            continue

        if is_sqlite:
            with op.batch_alter_table(table_name) as batch_op:
                for fk_name, local_col, ref_table, ref_col, ondelete in to_add:
                    batch_op.create_foreign_key(
                        fk_name,
                        ref_table,
                        [local_col],
                        [ref_col],
                        ondelete=ondelete,
                    )
        else:
            for fk_name, local_col, ref_table, ref_col, ondelete in to_add:
                op.create_foreign_key(
                    fk_name,
                    table_name,
                    ref_table,
                    [local_col],
                    [ref_col],
                    ondelete=ondelete,
                )

    # 3. Drop legacy Rails tables no longer used by FastAPI
    for legacy_table in LEGACY_RAILS_TABLES:
        if legacy_table in existing_tables:
            op.drop_table(legacy_table)


def downgrade() -> None:
    """Drop physical FKs and revert legacy user_id columns back to nullable VARCHAR.

    Dead Rails tables (`items`, `schema_migrations`, `ar_internal_metadata`) are not recreated.
    """
    bind = op.get_bind()
    is_sqlite = bind.dialect.name == "sqlite"
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())

    specs_by_table: dict[str, list[tuple[str, str, str, str, str]]] = defaultdict(list)
    for table_name, fk_name, local_col, ref_table, ref_col, ondelete in FOREIGN_KEY_SPECS:
        specs_by_table[table_name].append((fk_name, local_col, ref_table, ref_col, ondelete))

    for table_name, specs in specs_by_table.items():
        if table_name not in existing_tables:
            continue
        existing_fks = inspector.get_foreign_keys(table_name)
        fk_names_to_drop: list[str] = []
        for fk_name, local_col, ref_table, _ref_col, _ondelete in specs:
            matched = _find_matching_fk(
                existing_fks,
                fk_name=fk_name,
                local_col=local_col,
                ref_table=ref_table,
            )
            if matched and matched.get("name"):
                fk_names_to_drop.append(matched["name"])
        if not fk_names_to_drop:
            continue

        if is_sqlite:
            with op.batch_alter_table(table_name) as batch_op:
                for name in fk_names_to_drop:
                    batch_op.drop_constraint(name, type_="foreignkey")
        else:
            for name in fk_names_to_drop:
                op.drop_constraint(name, table_name, type_="foreignkey")

    inspector = sa.inspect(bind)
    for table_name in LEGACY_STR_USER_ID_TABLES:
        if table_name not in existing_tables:
            continue
        columns = {col["name"]: col for col in inspector.get_columns(table_name)}
        user_id_col = columns.get("user_id")
        if user_id_col is None:
            continue
        if _is_integer_type(user_id_col["type"]):
            if is_sqlite:
                with op.batch_alter_table(table_name) as batch_op:
                    batch_op.alter_column(
                        "user_id",
                        existing_type=sa.Integer(),
                        type_=sa.String(),
                        nullable=True,
                    )
            else:
                op.alter_column(
                    table_name,
                    "user_id",
                    existing_type=sa.Integer(),
                    type_=sa.String(),
                    nullable=True,
                    postgresql_using="user_id::varchar",
                )

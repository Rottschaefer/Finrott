"""Add pluggy_transactions staging table and unified transaction_items bundle table.

Revision ID: 0006_pluggy_tx_and_items
Revises: 0005_user_id_and_fks
Create Date: 2026-12-26 17:00:00.000000
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "0006_pluggy_tx_and_items"
down_revision: Union[str, Sequence[str], None] = "0005_user_id_and_fks"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _ensure_index(inspector: sa.Inspector, table_name: str, index_name: str, columns: list[str]) -> None:
    existing = {idx["name"] for idx in inspector.get_indexes(table_name)}
    if index_name not in existing:
        op.create_index(index_name, table_name, columns, unique=False)


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())

    # 1. Add last_transactions_synced_at to pluggy_items
    if "pluggy_items" in existing_tables:
        pluggy_item_cols = {col["name"] for col in inspector.get_columns("pluggy_items")}
        if "last_transactions_synced_at" not in pluggy_item_cols:
            with op.batch_alter_table("pluggy_items") as batch_op:
                batch_op.add_column(sa.Column("last_transactions_synced_at", sa.DateTime(), nullable=True))

    # 2. Create pluggy_transactions staging table
    if "pluggy_transactions" not in existing_tables:
        constraints: list[sa.Constraint] = [
            sa.UniqueConstraint(
                "user_id",
                "pluggy_transaction_id",
                name="uq_pluggy_tx_user_pluggy_id",
            )
        ]
        if "users" in existing_tables:
            constraints.append(
                sa.ForeignKeyConstraint(
                    ["user_id"],
                    ["users.id"],
                    name="fk_pluggy_transactions_user_id_users",
                    ondelete="CASCADE",
                )
            )
        if "transactions" in existing_tables:
            constraints.append(
                sa.ForeignKeyConstraint(
                    ["imported_transaction_id"],
                    ["transactions.id"],
                    name="fk_pluggy_transactions_imported_tx_id",
                    ondelete="SET NULL",
                )
            )

        op.create_table(
            "pluggy_transactions",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("user_id", sa.Integer(), nullable=False),
            sa.Column("pluggy_transaction_id", sa.String(), nullable=False),
            sa.Column("pluggy_item_id", sa.String(), nullable=False),
            sa.Column("pluggy_account_id", sa.String(), nullable=False),
            sa.Column("account_type", sa.String(), nullable=False),
            sa.Column("account_name", sa.String(), nullable=True),
            sa.Column("description", sa.Text(), nullable=True),
            sa.Column("description_raw", sa.Text(), nullable=True),
            sa.Column("amount", sa.Numeric(12, 2), nullable=False),
            sa.Column("currency_code", sa.String(), nullable=True, server_default="BRL"),
            sa.Column("date", sa.DateTime(), nullable=False),
            sa.Column("pluggy_status", sa.String(), nullable=True),
            sa.Column("transaction_type", sa.String(), nullable=True),
            sa.Column("operation_type", sa.String(), nullable=True),
            sa.Column("review_status", sa.String(), nullable=False, server_default="pending"),
            sa.Column("imported_transaction_id", sa.Integer(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            *constraints,
        )
        existing_tables.add("pluggy_transactions")

    inspector = sa.inspect(bind)
    if "pluggy_transactions" in existing_tables:
        _ensure_index(inspector, "pluggy_transactions", "ix_pluggy_transactions_user_id", ["user_id"])
        _ensure_index(
            inspector,
            "pluggy_transactions",
            "ix_pluggy_transactions_pluggy_transaction_id",
            ["pluggy_transaction_id"],
        )
        _ensure_index(inspector, "pluggy_transactions", "ix_pluggy_transactions_pluggy_item_id", ["pluggy_item_id"])
        _ensure_index(
            inspector,
            "pluggy_transactions",
            "ix_pluggy_transactions_pluggy_account_id",
            ["pluggy_account_id"],
        )
        _ensure_index(inspector, "pluggy_transactions", "ix_pluggy_transactions_review_status", ["review_status"])
        _ensure_index(
            inspector,
            "pluggy_transactions",
            "ix_pluggy_transactions_imported_transaction_id",
            ["imported_transaction_id"],
        )

    # 3. Create unified transaction_items bundle table
    if "transaction_items" not in existing_tables:
        item_constraints: list[sa.Constraint] = []
        if "users" in existing_tables:
            item_constraints.append(
                sa.ForeignKeyConstraint(
                    ["user_id"],
                    ["users.id"],
                    name="fk_transaction_items_user_id_users",
                    ondelete="CASCADE",
                )
            )
        if "transactions" in existing_tables:
            item_constraints.append(
                sa.ForeignKeyConstraint(
                    ["transaction_id"],
                    ["transactions.id"],
                    name="fk_transaction_items_transaction_id",
                    ondelete="CASCADE",
                )
            )
        if "pluggy_transactions" in existing_tables:
            item_constraints.append(
                sa.ForeignKeyConstraint(
                    ["pluggy_transaction_id"],
                    ["pluggy_transactions.id"],
                    name="fk_transaction_items_pluggy_tx_id",
                    ondelete="SET NULL",
                )
            )

        op.create_table(
            "transaction_items",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("user_id", sa.Integer(), nullable=False),
            sa.Column("transaction_id", sa.Integer(), nullable=False),
            sa.Column("pluggy_transaction_id", sa.Integer(), nullable=True),
            sa.Column("description", sa.Text(), nullable=False),
            sa.Column("amount", sa.Numeric(12, 2), nullable=False),
            sa.Column("date", sa.DateTime(), nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            *item_constraints,
        )
        existing_tables.add("transaction_items")

    inspector = sa.inspect(bind)
    if "transaction_items" in existing_tables:
        _ensure_index(inspector, "transaction_items", "ix_transaction_items_user_id", ["user_id"])
        _ensure_index(inspector, "transaction_items", "ix_transaction_items_transaction_id", ["transaction_id"])
        _ensure_index(
            inspector,
            "transaction_items",
            "ix_transaction_items_pluggy_transaction_id",
            ["pluggy_transaction_id"],
        )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())

    if "transaction_items" in existing_tables:
        op.drop_table("transaction_items")

    if "pluggy_transactions" in existing_tables:
        op.drop_table("pluggy_transactions")

    if "pluggy_items" in existing_tables:
        pluggy_item_cols = {col["name"] for col in inspector.get_columns("pluggy_items")}
        if "last_transactions_synced_at" in pluggy_item_cols:
            with op.batch_alter_table("pluggy_items") as batch_op:
                batch_op.drop_column("last_transactions_synced_at")

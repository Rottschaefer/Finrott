"""Add user_feature_flags, pluggy_items, and Pluggy sync columns on accounts.

Revision ID: 0002_pluggy_balance_sync
Revises: 0001_fixed_tx_validity
Create Date: 2026-12-17 23:15:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "0002_pluggy_balance_sync"
down_revision: Union[str, Sequence[str], None] = "0001_fixed_tx_validity"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

ACCOUNTS_INDEX_DEFS = (
    ("ix_accounts_pluggy_account_id", ["pluggy_account_id"], False),
    ("ix_accounts_pluggy_item_id", ["pluggy_item_id"], False),
    ("uq_accounts_user_pluggy_account", ["user_id", "pluggy_account_id"], True),
)


def upgrade() -> None:
    """Create feature flags and Pluggy tables and extend accounts idempotently."""
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())

    if "user_feature_flags" not in existing_tables:
        op.create_table(
            "user_feature_flags",
            sa.Column("user_id", sa.Integer(), nullable=False),
            sa.Column("flag_key", sa.String(), nullable=False),
            sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.PrimaryKeyConstraint("user_id", "flag_key"),
        )
        op.create_index(
            "ix_user_feature_flags_user_id",
            "user_feature_flags",
            ["user_id"],
            unique=False,
        )
    else:
        existing_ff_indexes = {idx["name"] for idx in inspector.get_indexes("user_feature_flags")}
        if "ix_user_feature_flags_user_id" not in existing_ff_indexes:
            op.create_index(
                "ix_user_feature_flags_user_id",
                "user_feature_flags",
                ["user_id"],
                unique=False,
            )

    if "pluggy_items" not in existing_tables:
        op.create_table(
            "pluggy_items",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("user_id", sa.Integer(), nullable=False),
            sa.Column("pluggy_item_id", sa.String(), nullable=False),
            sa.Column("connector_id", sa.Integer(), nullable=True),
            sa.Column("connector_name", sa.String(), nullable=True),
            sa.Column("last_synced_at", sa.DateTime(), nullable=True),
            sa.Column("last_sync_status", sa.String(), nullable=True),
            sa.Column("last_sync_error", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("user_id", "pluggy_item_id", name="uq_pluggy_items_user_item"),
        )
        op.create_index("ix_pluggy_items_user_id", "pluggy_items", ["user_id"], unique=False)
        op.create_index(
            "ix_pluggy_items_pluggy_item_id",
            "pluggy_items",
            ["pluggy_item_id"],
            unique=False,
        )
    else:
        existing_pi_indexes = {idx["name"] for idx in inspector.get_indexes("pluggy_items")}
        if "ix_pluggy_items_user_id" not in existing_pi_indexes:
            op.create_index("ix_pluggy_items_user_id", "pluggy_items", ["user_id"], unique=False)
        if "ix_pluggy_items_pluggy_item_id" not in existing_pi_indexes:
            op.create_index(
                "ix_pluggy_items_pluggy_item_id",
                "pluggy_items",
                ["pluggy_item_id"],
                unique=False,
            )

    if "accounts" in existing_tables:
        existing_cols = {col["name"] for col in inspector.get_columns("accounts")}
        with op.batch_alter_table("accounts") as batch_op:
            if "pluggy_account_id" not in existing_cols:
                batch_op.add_column(sa.Column("pluggy_account_id", sa.String(), nullable=True))
            if "pluggy_item_id" not in existing_cols:
                batch_op.add_column(sa.Column("pluggy_item_id", sa.String(), nullable=True))
            if "last_synced_at" not in existing_cols:
                batch_op.add_column(sa.Column("last_synced_at", sa.DateTime(), nullable=True))

        inspector = sa.inspect(bind)
        existing_acc_indexes = {idx["name"] for idx in inspector.get_indexes("accounts")}
        existing_acc_uniques = {
            uc.get("name") for uc in inspector.get_unique_constraints("accounts") if uc.get("name")
        }
        for index_name, columns, is_unique in ACCOUNTS_INDEX_DEFS:
            if index_name not in existing_acc_indexes and index_name not in existing_acc_uniques:
                op.create_index(index_name, "accounts", columns, unique=is_unique)


def downgrade() -> None:
    """Drop Pluggy columns/indexes from accounts and remove pluggy_items & user_feature_flags."""
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())

    if "accounts" in existing_tables:
        existing_acc_indexes = {idx["name"] for idx in inspector.get_indexes("accounts")}
        for index_name, _, _ in reversed(ACCOUNTS_INDEX_DEFS):
            if index_name in existing_acc_indexes:
                op.drop_index(index_name, table_name="accounts")

        existing_acc_uniques = {
            uc.get("name") for uc in inspector.get_unique_constraints("accounts") if uc.get("name")
        }
        if "uq_accounts_user_pluggy_account" in existing_acc_uniques:
            with op.batch_alter_table("accounts") as batch_op:
                batch_op.drop_constraint("uq_accounts_user_pluggy_account", type_="unique")

        existing_cols = {col["name"] for col in inspector.get_columns("accounts")}
        with op.batch_alter_table("accounts") as batch_op:
            if "last_synced_at" in existing_cols:
                batch_op.drop_column("last_synced_at")
            if "pluggy_item_id" in existing_cols:
                batch_op.drop_column("pluggy_item_id")
            if "pluggy_account_id" in existing_cols:
                batch_op.drop_column("pluggy_account_id")

    if "pluggy_items" in existing_tables:
        existing_pi_indexes = {idx["name"] for idx in inspector.get_indexes("pluggy_items")}
        if "ix_pluggy_items_pluggy_item_id" in existing_pi_indexes:
            op.drop_index("ix_pluggy_items_pluggy_item_id", table_name="pluggy_items")
        if "ix_pluggy_items_user_id" in existing_pi_indexes:
            op.drop_index("ix_pluggy_items_user_id", table_name="pluggy_items")
        op.drop_table("pluggy_items")

    if "user_feature_flags" in existing_tables:
        existing_ff_indexes = {idx["name"] for idx in inspector.get_indexes("user_feature_flags")}
        if "ix_user_feature_flags_user_id" in existing_ff_indexes:
            op.drop_index("ix_user_feature_flags_user_id", table_name="user_feature_flags")
        op.drop_table("user_feature_flags")

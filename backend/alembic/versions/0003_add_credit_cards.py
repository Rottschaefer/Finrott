"""Add credit_cards table and account_subtype column on accounts.

Revision ID: 0003_credit_cards
Revises: 0002_pluggy_balance_sync
Create Date: 2026-12-22 14:25:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "0003_credit_cards"
down_revision: Union[str, Sequence[str], None] = "0002_pluggy_balance_sync"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

CREDIT_CARD_INDEX_DEFS = (
    ("ix_credit_cards_user_id", ["user_id"], False),
    ("ix_credit_cards_pluggy_account_id", ["pluggy_account_id"], False),
    ("ix_credit_cards_pluggy_item_id", ["pluggy_item_id"], False),
)


def upgrade() -> None:
    """Create credit_cards table and add accounts.account_subtype idempotently."""
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())

    if "credit_cards" not in existing_tables:
        op.create_table(
            "credit_cards",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("user_id", sa.Integer(), nullable=False),
            sa.Column("bank_id", sa.Integer(), nullable=True),
            sa.Column("pluggy_account_id", sa.String(), nullable=False),
            sa.Column("pluggy_item_id", sa.String(), nullable=False),
            sa.Column("name", sa.String(), nullable=True),
            sa.Column("balance", sa.Float(), nullable=True),
            sa.Column("credit_limit", sa.Float(), nullable=True),
            sa.Column("available_credit_limit", sa.Float(), nullable=True),
            sa.Column("balance_due_date", sa.Date(), nullable=True),
            sa.Column("balance_close_date", sa.Date(), nullable=True),
            sa.Column("last_synced_at", sa.DateTime(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("user_id", "pluggy_account_id", name="uq_credit_cards_user_pluggy_account"),
        )
        for index_name, columns, is_unique in CREDIT_CARD_INDEX_DEFS:
            op.create_index(index_name, "credit_cards", columns, unique=is_unique)
    else:
        existing_cc_indexes = {idx["name"] for idx in inspector.get_indexes("credit_cards")}
        for index_name, columns, is_unique in CREDIT_CARD_INDEX_DEFS:
            if index_name not in existing_cc_indexes:
                op.create_index(index_name, "credit_cards", columns, unique=is_unique)

    if "accounts" in existing_tables:
        existing_cols = {col["name"] for col in inspector.get_columns("accounts")}
        if "account_subtype" not in existing_cols:
            with op.batch_alter_table("accounts") as batch_op:
                batch_op.add_column(sa.Column("account_subtype", sa.String(), nullable=True))


def downgrade() -> None:
    """Drop accounts.account_subtype and remove credit_cards table idempotently."""
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())

    if "accounts" in existing_tables:
        existing_cols = {col["name"] for col in inspector.get_columns("accounts")}
        if "account_subtype" in existing_cols:
            with op.batch_alter_table("accounts") as batch_op:
                batch_op.drop_column("account_subtype")

    if "credit_cards" in existing_tables:
        existing_cc_indexes = {idx["name"] for idx in inspector.get_indexes("credit_cards")}
        for index_name, _, _ in reversed(CREDIT_CARD_INDEX_DEFS):
            if index_name in existing_cc_indexes:
                op.drop_index(index_name, table_name="credit_cards")
        op.drop_table("credit_cards")

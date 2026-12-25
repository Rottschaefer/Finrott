"""Add custom_name and custom_primary_color to accounts and credit_cards.

Revision ID: 0004_account_customization
Revises: 0003_credit_cards
Create Date: 2026-12-25 19:58:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "0004_account_customization"
down_revision: Union[str, Sequence[str], None] = "0003_credit_cards"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TARGET_TABLES = ("accounts", "credit_cards")
CUSTOM_COLUMNS = ("custom_name", "custom_primary_color")


def upgrade() -> None:
    """Add custom_name and custom_primary_color idempotently on accounts and credit_cards."""
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())

    for table_name in TARGET_TABLES:
        if table_name not in existing_tables:
            continue
        existing_cols = {col["name"] for col in inspector.get_columns(table_name)}
        with op.batch_alter_table(table_name) as batch_op:
            for col_name in CUSTOM_COLUMNS:
                if col_name not in existing_cols:
                    batch_op.add_column(sa.Column(col_name, sa.String(), nullable=True))


def downgrade() -> None:
    """Drop custom_name and custom_primary_color idempotently from accounts and credit_cards."""
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())

    for table_name in reversed(TARGET_TABLES):
        if table_name not in existing_tables:
            continue
        existing_cols = {col["name"] for col in inspector.get_columns(table_name)}
        with op.batch_alter_table(table_name) as batch_op:
            for col_name in reversed(CUSTOM_COLUMNS):
                if col_name in existing_cols:
                    batch_op.drop_column(col_name)

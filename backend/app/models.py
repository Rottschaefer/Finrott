from datetime import UTC, date as DateType, datetime
from decimal import Decimal

from pydantic import NaiveDatetime
from sqlalchemy import Column, Numeric, Text, UniqueConstraint
from sqlmodel import Field, SQLModel


def utc_now() -> datetime:
    """Retorna datetime UTC naive compatível com colunas TIMESTAMP sem timezone do Rails."""
    return datetime.now(UTC).replace(tzinfo=None)


class User(SQLModel, table=True):
    """Tabela `users` — compatível com o schema existente do Rails (has_secure_password)."""

    __tablename__ = "users"

    id: int | None = Field(default=None, primary_key=True)
    name: str
    email: str = Field(index=True, unique=True)
    password_digest: str
    created_at: NaiveDatetime = Field(default_factory=utc_now)
    updated_at: NaiveDatetime = Field(default_factory=utc_now)


class Bank(SQLModel, table=True):
    """Tabela `banks` — informações visuais das instituições financeiras."""

    __tablename__ = "banks"

    id: int | None = Field(default=None, primary_key=True)
    name: str | None = None
    primary_color: str | None = None
    institution_url: str | None = None
    institution_image_url: str | None = None
    created_at: NaiveDatetime = Field(default_factory=utc_now)
    updated_at: NaiveDatetime = Field(default_factory=utc_now)


class Account(SQLModel, table=True):
    """Tabela `accounts` — `user_id` é INTEGER no schema atual do PostgreSQL."""

    __tablename__ = "accounts"
    __table_args__ = (
        UniqueConstraint("user_id", "pluggy_account_id", name="uq_accounts_user_pluggy_account"),
    )

    id: int | None = Field(default=None, primary_key=True)
    user_id: int = Field(index=True)
    bank_name: str | None = None
    balance: float | None = 0.0
    bank_id: int | None = None
    pluggy_account_id: str | None = Field(default=None, index=True)
    pluggy_item_id: str | None = Field(default=None, index=True)
    account_subtype: str | None = None
    custom_name: str | None = None
    custom_primary_color: str | None = None
    last_synced_at: NaiveDatetime | None = None
    created_at: NaiveDatetime = Field(default_factory=utc_now)
    updated_at: NaiveDatetime = Field(default_factory=utc_now)


class CreditCard(SQLModel, table=True):
    """Tabela `credit_cards` — cartões de crédito sincronizados via Pluggy (separados de `accounts`)."""

    __tablename__ = "credit_cards"
    __table_args__ = (
        UniqueConstraint("user_id", "pluggy_account_id", name="uq_credit_cards_user_pluggy_account"),
    )

    id: int | None = Field(default=None, primary_key=True)
    user_id: int = Field(index=True)
    bank_id: int | None = None
    pluggy_account_id: str = Field(index=True)
    pluggy_item_id: str = Field(index=True)
    name: str | None = None
    balance: float | None = 0.0
    credit_limit: float | None = None
    available_credit_limit: float | None = None
    balance_due_date: DateType | None = None
    balance_close_date: DateType | None = None
    custom_name: str | None = None
    custom_primary_color: str | None = None
    last_synced_at: NaiveDatetime | None = None
    created_at: NaiveDatetime = Field(default_factory=utc_now)
    updated_at: NaiveDatetime = Field(default_factory=utc_now)


class UserFeatureFlag(SQLModel, table=True):
    """Tabela `user_feature_flags` — flags de funcionalidades habilitadas por usuário."""

    __tablename__ = "user_feature_flags"

    user_id: int = Field(primary_key=True, index=True)
    flag_key: str = Field(primary_key=True)
    enabled: bool = Field(default=False)
    created_at: NaiveDatetime = Field(default_factory=utc_now)
    updated_at: NaiveDatetime = Field(default_factory=utc_now)


class PluggyItem(SQLModel, table=True):
    """Tabela `pluggy_items` — conexões Pluggy (Item IDs) vinculadas a cada usuário."""

    __tablename__ = "pluggy_items"
    __table_args__ = (
        UniqueConstraint("user_id", "pluggy_item_id", name="uq_pluggy_items_user_item"),
    )

    id: int | None = Field(default=None, primary_key=True)
    user_id: int = Field(index=True)
    pluggy_item_id: str = Field(index=True)
    connector_id: int | None = None
    connector_name: str | None = None
    last_synced_at: NaiveDatetime | None = None
    last_sync_status: str | None = None
    last_sync_error: str | None = Field(default=None, sa_column=Column(Text, nullable=True))
    created_at: NaiveDatetime = Field(default_factory=utc_now)
    updated_at: NaiveDatetime = Field(default_factory=utc_now)


class Transaction(SQLModel, table=True):
    """Tabela `transactions` — `user_id` é VARCHAR no schema legado do PostgreSQL."""

    __tablename__ = "transactions"

    id: int | None = Field(default=None, primary_key=True)
    pluggy_id: str | None = None
    description: str | None = Field(default=None, sa_column=Column(Text, nullable=True))
    currency_code: str | None = None
    amount: Decimal | None = Field(default=None, sa_column=Column(Numeric, nullable=True))
    date: NaiveDatetime | None = None
    category: str | None = None
    category_id: str | None = None
    account_pluggy_id: str | None = None
    status: str | None = None
    transaction_type: str | None = None
    merchant_business_name: str | None = None
    merchant_category: str | None = None
    user_id: str | None = Field(default=None, index=True)
    created_at: NaiveDatetime = Field(default_factory=utc_now)
    updated_at: NaiveDatetime = Field(default_factory=utc_now)


class FixedTransaction(SQLModel, table=True):
    """Tabela `fixed_transactions` — `user_id` e `date` são VARCHAR no schema legado."""

    __tablename__ = "fixed_transactions"

    id: int | None = Field(default=None, primary_key=True)
    user_id: str | None = Field(default=None, index=True)
    category: str | None = None
    description: str | None = None
    amount: float | None = 0.0
    date: str | None = None
    series_id: str | None = Field(default=None, index=True)
    effective_from: DateType | None = Field(default=None, index=True)
    effective_until: DateType | None = Field(default=None, index=True)
    created_at: NaiveDatetime = Field(default_factory=utc_now)
    updated_at: NaiveDatetime = Field(default_factory=utc_now)

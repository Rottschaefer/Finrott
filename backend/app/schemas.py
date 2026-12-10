from datetime import date, datetime, time
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, EmailStr, Field, model_validator


def unwrap_key(data: Any, key: str) -> Any:
    """Aceita tanto o formato com wrapper do Rails (`{key: {...}}`) quanto JSON direto."""
    if isinstance(data, dict) and key in data and isinstance(data[key], dict):
        return data[key]
    return data


def parse_datetime_value(value: Any) -> datetime | None:
    """Converte strings ISO ou YYYY-MM-DD enviadas pelo frontend em datetime."""
    if value is None or isinstance(value, datetime):
        return value
    if isinstance(value, date):
        return datetime.combine(value, time.min)
    if isinstance(value, str):
        cleaned = value.strip()
        if not cleaned:
            return None
        if cleaned.endswith("Z"):
            cleaned = cleaned[:-1]
        try:
            dt = datetime.fromisoformat(cleaned)
            return dt.replace(tzinfo=None)
        except ValueError:
            parsed_date = date.fromisoformat(cleaned[:10])
            return datetime.combine(parsed_date, time.min)
    raise ValueError("Data inválida")


# ==========================================
# Auth & Users
# ==========================================


class UserCreate(BaseModel):
    name: str = Field(min_length=2)
    email: EmailStr
    password: str = Field(min_length=1)

    @model_validator(mode="before")
    @classmethod
    def unwrap_user(cls, data: Any) -> Any:
        return unwrap_key(data, "user")


class UserPublic(BaseModel):
    id: int
    name: str
    email: str
    created_at: datetime
    updated_at: datetime


class AuthResponse(BaseModel):
    id: int
    name: str
    email: str
    token: str


class LoginRequest(BaseModel):
    email: str | None = None
    password: str | None = None

    @model_validator(mode="before")
    @classmethod
    def unwrap_auth(cls, data: Any) -> Any:
        if data is None:
            return {}
        return unwrap_key(data, "auth")


# ==========================================
# Banks & Accounts
# ==========================================


class BankPayload(BaseModel):
    name: str | None = None
    primary_color: str | None = None
    institution_url: str | None = None
    institution_image_url: str | None = None

    @model_validator(mode="before")
    @classmethod
    def unwrap_bank(cls, data: Any) -> Any:
        return unwrap_key(data, "bank")


class AccountCreate(BaseModel):
    bank_name: str
    balance: float = 0.0
    primary_color: str | None = None
    bank_id: int | None = None

    @model_validator(mode="before")
    @classmethod
    def unwrap_account(cls, data: Any) -> Any:
        return unwrap_key(data, "account")


class AccountUpdate(BaseModel):
    bank_name: str | None = None
    balance: float | None = None
    primary_color: str | None = None
    bank_id: int | None = None

    @model_validator(mode="before")
    @classmethod
    def unwrap_account(cls, data: Any) -> Any:
        return unwrap_key(data, "account")


class AccountResponse(BaseModel):
    id: int
    user_id: int
    bank_name: str | None = None
    balance: float | None = 0.0
    bank_id: int | None = None
    name: str | None = None
    primary_color: str | None = None
    institution_url: str | None = None
    institution_image_url: str | None = None
    created_at: datetime
    updated_at: datetime


# ==========================================
# Transactions & Fixed Transactions
# ==========================================


class TransactionItemInput(BaseModel):
    pluggy_id: str | None = None
    description: str | None = None
    currency_code: str | None = None
    amount: Decimal
    date: datetime | None = None
    category: str | None = None
    category_id: str | None = None
    account_pluggy_id: str | None = None
    status: str | None = None
    transaction_type: str | None = None
    merchant_business_name: str | None = None
    merchant_category: str | None = None

    @model_validator(mode="before")
    @classmethod
    def coerce_date(cls, data: Any) -> Any:
        if isinstance(data, dict) and "date" in data:
            data = {**data, "date": parse_datetime_value(data["date"])}
        return data


class TransactionsBatchInput(BaseModel):
    """Aceita `{ transactions: [...] }` (formato do frontend) ou um objeto único."""

    transactions: list[TransactionItemInput] = Field(min_length=1)

    @model_validator(mode="before")
    @classmethod
    def normalize_batch(cls, data: Any) -> Any:
        if isinstance(data, dict) and "transactions" not in data:
            return {"transactions": [unwrap_key(data, "transaction")]}
        return data


class TransactionUpdateInput(BaseModel):
    """Aceita `{ transactions: [{...}] }` (enviado pelo TransactionInfoPopUp) ou objeto plano."""

    description: str | None = None
    amount: Decimal | None = None
    date: datetime | None = None
    category: str | None = None
    category_id: str | None = None
    currency_code: str | None = None
    status: str | None = None
    transaction_type: str | None = None
    merchant_business_name: str | None = None
    merchant_category: str | None = None

    @model_validator(mode="before")
    @classmethod
    def unwrap_update(cls, data: Any) -> Any:
        if isinstance(data, dict) and "transactions" in data and isinstance(data["transactions"], list):
            if not data["transactions"]:
                raise ValueError("Lista de transações vazia")
            data = data["transactions"][0]
        else:
            data = unwrap_key(data, "transaction")
        if isinstance(data, dict) and "date" in data:
            data = {**data, "date": parse_datetime_value(data["date"])}
        return data


class CategoryAmountItem(BaseModel):
    category_id: str | None = None
    category: str | None = None
    total_amount: float


class AmountsPerCategoryResponse(BaseModel):
    amountsPerCategory: list[CategoryAmountItem]


class TransactionsPerCategoryResponse(BaseModel):
    transactionsPerCategory: list[Any]


class FixedTransactionCreate(BaseModel):
    description: str
    amount: float
    category: str
    date: str | None = None

    @model_validator(mode="before")
    @classmethod
    def unwrap_fixed(cls, data: Any) -> Any:
        return unwrap_key(data, "fixed_transaction")


class FixedTransactionUpdate(BaseModel):
    description: str | None = None
    amount: float | None = None
    category: str | None = None
    date: str | None = None

    @model_validator(mode="before")
    @classmethod
    def unwrap_fixed(cls, data: Any) -> Any:
        return unwrap_key(data, "fixed_transaction")

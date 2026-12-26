from datetime import date as DateType, datetime, time
from decimal import Decimal
import re
from typing import Any, Literal

from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator

_PLUGGY_ITEM_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,128}$")
_HEX_COLOR_RE = re.compile(r"^(?:[0-9A-Fa-f]{3}|[0-9A-Fa-f]{6})$")


def normalize_hex_color(value: str | None) -> str | None:
    """Valida e normaliza cores hexadecimais (3 ou 6 dígitos, sem `#`) contra CSS injection."""
    if value is None:
        return None
    cleaned = value.strip().lstrip("#").strip()
    if not cleaned:
        return None
    if not _HEX_COLOR_RE.match(cleaned):
        raise ValueError("primary_color deve ser um código hexadecimal válido (3 ou 6 dígitos)")
    return cleaned


def normalize_custom_name(value: str | None) -> str | None:
    """Normaliza nome personalizado de conta/cartão (vazio vira None; máximo 120 caracteres)."""
    if value is None:
        return None
    cleaned = " ".join(value.strip().split())
    if not cleaned:
        return None
    if len(cleaned) > 120:
        raise ValueError("custom_name deve ter no máximo 120 caracteres")
    return cleaned


def unwrap_key(data: Any, key: str) -> Any:
    """Aceita tanto o formato com wrapper do Rails (`{key: {...}}`) quanto JSON direto."""
    if isinstance(data, dict) and key in data and isinstance(data[key], dict):
        return data[key]
    return data


def parse_datetime_value(value: Any) -> datetime | None:
    """Converte strings ISO ou YYYY-MM-DD enviadas pelo frontend em datetime."""
    if value is None or isinstance(value, datetime):
        return value
    if isinstance(value, DateType):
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
            parsed_date = DateType.fromisoformat(cleaned[:10])
            return datetime.combine(parsed_date, time.min)
    raise ValueError("Data inválida")


# ==========================================
# Auth & Users
# ==========================================


class UserCreate(BaseModel):
    name: str
    email: EmailStr
    password: str

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("O nome deve ter no mínimo 2 caracteres.")
        return cleaned

    @field_validator("password")
    @classmethod
    def validate_password(cls, value: str) -> str:
        if len(value) < 8:
            raise ValueError("A senha deve ter no mínimo 8 caracteres.")
        return value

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

    @field_validator("primary_color")
    @classmethod
    def validate_primary_color(cls, value: str | None) -> str | None:
        return normalize_hex_color(value)

    @model_validator(mode="before")
    @classmethod
    def unwrap_bank(cls, data: Any) -> Any:
        return unwrap_key(data, "bank")


class AccountCreate(BaseModel):
    bank_name: str
    balance: float = 0.0
    primary_color: str | None = None
    bank_id: int | None = None

    @field_validator("primary_color")
    @classmethod
    def validate_primary_color(cls, value: str | None) -> str | None:
        return normalize_hex_color(value)

    @model_validator(mode="before")
    @classmethod
    def unwrap_account(cls, data: Any) -> Any:
        return unwrap_key(data, "account")


class AccountUpdate(BaseModel):
    bank_name: str | None = None
    balance: float | None = None
    primary_color: str | None = None
    bank_id: int | None = None
    custom_name: str | None = None
    custom_primary_color: str | None = None
    reset_customization: bool = False

    @field_validator("primary_color", "custom_primary_color")
    @classmethod
    def validate_primary_color(cls, value: str | None) -> str | None:
        return normalize_hex_color(value)

    @field_validator("custom_name")
    @classmethod
    def validate_custom_name(cls, value: str | None) -> str | None:
        return normalize_custom_name(value)

    @model_validator(mode="before")
    @classmethod
    def unwrap_account(cls, data: Any) -> Any:
        return unwrap_key(data, "account")


class CreditItemCustomizationUpdate(BaseModel):
    custom_name: str | None = None
    custom_primary_color: str | None = None
    reset_customization: bool = False

    @field_validator("custom_primary_color")
    @classmethod
    def validate_primary_color(cls, value: str | None) -> str | None:
        return normalize_hex_color(value)

    @field_validator("custom_name")
    @classmethod
    def validate_custom_name(cls, value: str | None) -> str | None:
        return normalize_custom_name(value)

    @model_validator(mode="before")
    @classmethod
    def unwrap_credit_item(cls, data: Any) -> Any:
        unwrapped = unwrap_key(data, "credit_card")
        return unwrap_key(unwrapped, "account")


class AccountCreditCardSummary(BaseModel):
    balance: float = 0.0
    credit_limit: float | None = None
    available_credit_limit: float | None = None
    due_date: DateType | None = None
    close_date: DateType | None = None
    card_count: int = 1


class AccountResponse(BaseModel):
    id: int | None = None
    user_id: int
    bank_name: str | None = None
    balance: float | None = 0.0
    bank_id: int | None = None
    name: str | None = None
    primary_color: str | None = None
    institution_url: str | None = None
    institution_image_url: str | None = None
    pluggy_account_id: str | None = None
    pluggy_item_id: str | None = None
    account_type: Literal["bank", "credit_only"] = "bank"
    account_subtype: str | None = None
    card_key: str | None = None
    custom_name: str | None = None
    custom_primary_color: str | None = None
    default_bank_name: str | None = None
    default_primary_color: str | None = None
    is_synced: bool = False
    credit_card: AccountCreditCardSummary | None = None
    last_synced_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class PluggyConnectionCreate(BaseModel):
    pluggy_item_id: str = Field(min_length=1)

    @field_validator("pluggy_item_id")
    @classmethod
    def strip_item_id(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("pluggy_item_id não pode ser vazio")
        if not _PLUGGY_ITEM_ID_RE.match(cleaned):
            raise ValueError("pluggy_item_id contém caracteres inválidos")
        return cleaned

    @model_validator(mode="before")
    @classmethod
    def unwrap_connection(cls, data: Any) -> Any:
        return unwrap_key(data, "connection")


class PluggyConnectionResponse(BaseModel):
    id: int
    pluggy_item_id: str
    connector_id: int | None = None
    connector_name: str | None = None
    last_synced_at: datetime | None = None
    last_sync_status: str | None = None
    last_sync_error: str | None = None
    created_at: datetime
    updated_at: datetime


class PluggySyncErrorItem(BaseModel):
    pluggy_item_id: str
    error: str


class AccountsSyncResponse(BaseModel):
    synced_items: int
    synced_accounts: int
    synced_credit_cards: int = 0
    errors: list[PluggySyncErrorItem]
    accounts: list[AccountResponse]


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


def parse_month_start(value: Any) -> DateType | None:
    """Normaliza datas (`YYYY-MM`, `YYYY-MM-DD`, ISO ou date/datetime) para o 1º dia do mês."""
    if value is None:
        return None
    if isinstance(value, datetime):
        return DateType(value.year, value.month, 1)
    if isinstance(value, DateType):
        return DateType(value.year, value.month, 1)
    if isinstance(value, str):
        cleaned = value.strip()
        if not cleaned:
            return None
        if len(cleaned) == 7 and cleaned[4] == "-":
            year_str, month_str = cleaned.split("-")
            year_num = int(year_str)
            month_num = int(month_str)
            return DateType(year_num, month_num, 1)
        parsed_dt = parse_datetime_value(cleaned)
        if parsed_dt is None:
            return None
        return DateType(parsed_dt.year, parsed_dt.month, 1)
    raise ValueError("Competência mensal inválida")


FixedTransactionScope = Literal["this_month", "from_this_month", "all"]


class FixedTransactionCreate(BaseModel):
    description: str
    amount: float
    category: str
    date: str | None = None
    effective_from: DateType | None = None
    effective_until: DateType | None = None

    @model_validator(mode="before")
    @classmethod
    def unwrap_fixed(cls, data: Any) -> Any:
        unwrapped = unwrap_key(data, "fixed_transaction")
        if isinstance(unwrapped, dict):
            updated = dict(unwrapped)
            if "effective_from" in updated:
                updated["effective_from"] = parse_month_start(updated["effective_from"])
            if "effective_until" in updated:
                updated["effective_until"] = parse_month_start(updated["effective_until"])
            return updated
        return unwrapped

    @model_validator(mode="after")
    def validate_validity_range(self) -> "FixedTransactionCreate":
        if (
            self.effective_from is not None
            and self.effective_until is not None
            and self.effective_until < self.effective_from
        ):
            raise ValueError("effective_until não pode ser anterior a effective_from")
        return self


class FixedTransactionUpdate(BaseModel):
    description: str | None = None
    amount: float | None = None
    category: str | None = None
    date: str | None = None
    effective_until: DateType | None = None
    scope: FixedTransactionScope | None = None
    month: int | None = None
    year: int | None = None

    @field_validator("month")
    @classmethod
    def validate_month_range(cls, value: int | None) -> int | None:
        if value is not None and (value < 1 or value > 12):
            raise ValueError("month deve estar entre 1 e 12")
        return value

    @model_validator(mode="before")
    @classmethod
    def unwrap_fixed(cls, data: Any) -> Any:
        unwrapped = unwrap_key(data, "fixed_transaction")
        if isinstance(unwrapped, dict) and "effective_until" in unwrapped:
            return {
                **unwrapped,
                "effective_until": parse_month_start(unwrapped["effective_until"]),
            }
        return unwrapped


# ==========================================
# Pending Pluggy Transactions & Bundles
# ==========================================


def _require_non_empty_text(value: str, field_name: str) -> str:
    cleaned = " ".join(value.strip().split())
    if not cleaned:
        raise ValueError(f"{field_name} não pode ser vazio")
    return cleaned


def _require_positive_decimal(value: Decimal, field_name: str) -> Decimal:
    if not value.is_finite() or value <= 0:
        raise ValueError(f"{field_name} deve ser maior que zero")
    return value.quantize(Decimal("0.01"))


class TransactionBundleItemInput(BaseModel):
    description: str
    amount: Decimal
    date: datetime | None = None

    @field_validator("description")
    @classmethod
    def validate_description(cls, value: str) -> str:
        return _require_non_empty_text(value, "description")

    @field_validator("amount")
    @classmethod
    def validate_amount(cls, value: Decimal) -> Decimal:
        return _require_positive_decimal(value, "amount")

    @model_validator(mode="before")
    @classmethod
    def coerce_date(cls, data: Any) -> Any:
        if isinstance(data, dict) and "date" in data:
            return {**data, "date": parse_datetime_value(data["date"])}
        return data


class TransactionBundleItemResponse(BaseModel):
    id: int
    transaction_id: int
    pluggy_transaction_id: int | None = None
    source: Literal["pluggy", "manual"]
    description: str
    amount: float
    date: datetime
    created_at: datetime


class TransactionWithItemsResponse(BaseModel):
    id: int | None = None
    pluggy_id: str | None = None
    description: str | None = None
    currency_code: str | None = None
    amount: float | None = None
    date: datetime | None = None
    category: str | None = None
    category_id: str | None = None
    account_pluggy_id: str | None = None
    status: str | None = None
    transaction_type: str | None = None
    merchant_business_name: str | None = None
    merchant_category: str | None = None
    user_id: int
    created_at: datetime
    updated_at: datetime
    items_count: int = 0
    items: list[TransactionBundleItemResponse] | None = None


class PendingTransactionResponse(BaseModel):
    id: int
    pluggy_transaction_id: str
    pluggy_item_id: str
    pluggy_account_id: str
    account_type: str
    account_name: str | None = None
    description: str | None = None
    description_raw: str | None = None
    amount: float
    currency_code: str | None = None
    date: datetime
    pluggy_status: str | None = None
    operation_type: str | None = None
    review_status: str
    imported_transaction_id: int | None = None


class PendingTransactionsSummaryResponse(BaseModel):
    pending_count: int
    total_amount: float


class PendingTransactionsSyncResponse(BaseModel):
    synced_items: int
    synced_transactions: int
    pending_count: int
    errors: list[PluggySyncErrorItem]


class PendingApproveInput(BaseModel):
    description: str
    amount: Decimal
    date: datetime
    category: str
    category_id: str

    @field_validator("description", "category", "category_id")
    @classmethod
    def validate_required_text(cls, value: str) -> str:
        return _require_non_empty_text(value, "Campo obrigatório")

    @field_validator("amount")
    @classmethod
    def validate_amount(cls, value: Decimal) -> Decimal:
        return _require_positive_decimal(value, "amount")

    @model_validator(mode="before")
    @classmethod
    def coerce_date(cls, data: Any) -> Any:
        if isinstance(data, dict) and "date" in data:
            return {**data, "date": parse_datetime_value(data["date"])}
        return data


class PendingIgnoreInput(BaseModel):
    pending_ids: list[int] = Field(min_length=1)


class PendingIgnoreResponse(BaseModel):
    ignored_count: int


class PendingBundleInput(BaseModel):
    pending_ids: list[int] = Field(min_length=1)
    description: str
    category: str
    category_id: str
    date: datetime
    amount: Decimal | None = None
    manual_items: list[TransactionBundleItemInput] = Field(default_factory=list)

    @field_validator("description", "category", "category_id")
    @classmethod
    def validate_required_text(cls, value: str) -> str:
        return _require_non_empty_text(value, "Campo obrigatório")

    @field_validator("amount")
    @classmethod
    def validate_optional_amount(cls, value: Decimal | None) -> Decimal | None:
        if value is None:
            return None
        return _require_positive_decimal(value, "amount")

    @model_validator(mode="before")
    @classmethod
    def coerce_date(cls, data: Any) -> Any:
        if isinstance(data, dict) and "date" in data:
            return {**data, "date": parse_datetime_value(data["date"])}
        return data


class PendingAttachInput(BaseModel):
    pending_ids: list[int] = Field(min_length=1)
    target_transaction_id: int

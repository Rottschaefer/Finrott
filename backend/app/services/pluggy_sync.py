from datetime import date as DateType, datetime, timedelta
from decimal import Decimal, InvalidOperation
import re
from typing import Any
from zoneinfo import ZoneInfo

from sqlmodel import Session, select

from app.config import settings
from app.feature_flags import FeatureFlag, is_feature_enabled
from app.models import Account, Bank, CreditCard, PluggyItem, PluggyTransaction, User, utc_now
from app.services.pluggy_client import PluggyClient, PluggyError

_GENERIC_PROXY_CONNECTOR_NAMES = {"meupluggy", "meu pluggy"}
_ISO_DATE_PREFIX_RE = re.compile(r"^(\d{4}-\d{2}-\d{2})")
_HEX_COLOR_RE = re.compile(r"^(?:[0-9A-Fa-f]{3}|[0-9A-Fa-f]{6})$")
_BRT_TZ = ZoneInfo("America/Sao_Paulo")


def _sanitize_hex_color(value: Any) -> str | None:
    cleaned = _clean_text(value)
    if not cleaned:
        return None
    normalized = cleaned.lstrip("#").strip()
    if not _HEX_COLOR_RE.match(normalized):
        return None
    return normalized


def _clean_text(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    normalized = " ".join(value.strip().split())
    return normalized or None


def _is_generic_proxy_name(name: str | None) -> bool:
    if not name:
        return False
    return name.strip().lower() in _GENERIC_PROXY_CONNECTOR_NAMES


def _parse_pluggy_date(value: Any) -> DateType | None:
    """Extrai YYYY-MM-DD sem conversão de fuso horário para evitar deslocamento de dia."""
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, DateType):
        return value
    if isinstance(value, str):
        match = _ISO_DATE_PREFIX_RE.match(value.strip())
        if not match:
            return None
        try:
            return DateType.fromisoformat(match.group(1))
        except ValueError:
            return None
    return None


def _parse_optional_float(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _parse_optional_decimal(value: Any) -> Decimal | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        dec = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        return None
    if not dec.is_finite():
        return None
    return dec


def _parse_pluggy_local_datetime(value: Any) -> datetime | None:
    """Converte timestamps ISO UTC da Pluggy para datetime naive em America/Sao_Paulo."""
    if value is None:
        return None
    if isinstance(value, datetime):
        if value.tzinfo is not None:
            return value.astimezone(_BRT_TZ).replace(tzinfo=None)
        return value
    if isinstance(value, DateType):
        return datetime(value.year, value.month, value.day)
    if isinstance(value, str):
        cleaned = value.strip()
        if not cleaned:
            return None
        if len(cleaned) == 10 and _ISO_DATE_PREFIX_RE.match(cleaned):
            try:
                parsed_date = DateType.fromisoformat(cleaned)
                return datetime(parsed_date.year, parsed_date.month, parsed_date.day)
            except ValueError:
                return None
        normalized = f"{cleaned[:-1]}+00:00" if cleaned.endswith("Z") else cleaned
        try:
            dt = datetime.fromisoformat(normalized)
            if dt.tzinfo is not None:
                return dt.astimezone(_BRT_TZ).replace(tzinfo=None)
            return dt
        except ValueError:
            match = _ISO_DATE_PREFIX_RE.match(cleaned)
            if not match:
                return None
            try:
                parsed_date = DateType.fromisoformat(match.group(1))
                return datetime(parsed_date.year, parsed_date.month, parsed_date.day)
            except ValueError:
                return None
    return None


def _is_expense_outflow(raw_tx: dict[str, Any], account_type: str, raw_amount: Decimal) -> bool:
    """Fase 1: mantém apenas saídas (DEBIT), excluindo entradas CREDIT e PAGAMENTO_FATURA."""
    op_type = (_clean_text(raw_tx.get("operationType")) or "").upper()
    if op_type == "PAGAMENTO_FATURA":
        return False
    tx_type = (_clean_text(raw_tx.get("type")) or "").upper()
    if tx_type == "CREDIT":
        return False
    if tx_type == "DEBIT":
        return raw_amount != 0
    if account_type == "BANK":
        return raw_amount < 0
    return raw_amount > 0


def format_synced_account_name(
    connector_name: str | None,
    account_name: str | None,
    marketing_name: str | None,
    *,
    default_name: str = "Conta Bancária",
) -> str:
    """Monta um nome legível para o card da conta evitando prefixo genérico do proxy."""
    clean_connector = _clean_text(connector_name)
    if _is_generic_proxy_name(clean_connector):
        clean_connector = None

    clean_account = _clean_text(account_name)
    clean_marketing = _clean_text(marketing_name)

    if clean_connector:
        acct_label = clean_account or clean_marketing
    else:
        acct_label = clean_marketing or clean_account

    if clean_connector and acct_label:
        if clean_connector.lower() in acct_label.lower():
            return acct_label
        return f"{clean_connector} - {acct_label}"

    return acct_label or clean_connector or default_name


def upsert_pluggy_bank(session: Session, connector: dict[str, Any] | None) -> Bank | None:
    """Cria ou atualiza metadados visuais do banco na tabela `banks` sem `#` na cor."""
    if not isinstance(connector, dict) or not connector:
        return None

    name = _clean_text(connector.get("name"))
    primary_color = _sanitize_hex_color(connector.get("primaryColor"))
    institution_url = _clean_text(connector.get("institutionUrl"))
    institution_image_url = _clean_text(connector.get("imageUrl"))

    if _is_generic_proxy_name(name) and not primary_color and not institution_image_url:
        return None
    if not name and not primary_color and not institution_image_url:
        return None

    existing_bank = session.exec(
        select(Bank).where(
            Bank.name == name,
            Bank.primary_color == primary_color,
        )
    ).first()

    now = utc_now()
    if existing_bank is not None:
        changed = False
        if institution_url and existing_bank.institution_url != institution_url:
            existing_bank.institution_url = institution_url
            changed = True
        if institution_image_url and existing_bank.institution_image_url != institution_image_url:
            existing_bank.institution_image_url = institution_image_url
            changed = True
        if changed:
            existing_bank.updated_at = now
            session.add(existing_bank)
            session.flush()
        return existing_bank

    bank = Bank(
        name=name,
        primary_color=primary_color,
        institution_url=institution_url,
        institution_image_url=institution_image_url,
        created_at=now,
        updated_at=now,
    )
    session.add(bank)
    session.flush()
    return bank


def sync_pluggy_item(
    session: Session,
    pluggy_item: PluggyItem,
    client: PluggyClient,
    *,
    item_payload: dict[str, Any] | None = None,
) -> dict[str, list[Any]]:
    """Sincroniza contas BANK e cartões CREDIT de um PluggyItem como espelho fiel no banco local."""
    resolved_item = item_payload if item_payload is not None else client.get_item(pluggy_item.pluggy_item_id)
    raw_accounts = client.list_accounts(pluggy_item.pluggy_item_id)
    bank_accounts = [acc for acc in raw_accounts if acc.get("type") == "BANK"]
    credit_accounts = [acc for acc in raw_accounts if acc.get("type") == "CREDIT"]

    connector = resolved_item.get("connector")
    connector_dict = connector if isinstance(connector, dict) else {}
    raw_connector_id = connector_dict.get("id")
    connector_id = int(raw_connector_id) if isinstance(raw_connector_id, int) else None
    connector_name = _clean_text(connector_dict.get("name"))

    bank = upsert_pluggy_bank(session, connector_dict)
    now = utc_now()

    pluggy_item.connector_id = connector_id
    pluggy_item.connector_name = connector_name

    synced_accounts: list[Account] = []
    for raw_acc in bank_accounts:
        raw_acc_id = raw_acc.get("id")
        if raw_acc_id is None or not str(raw_acc_id).strip():
            continue
        pluggy_account_id = str(raw_acc_id).strip()
        parsed_balance = _parse_optional_float(raw_acc.get("balance"))
        balance = parsed_balance if parsed_balance is not None else 0.0
        account_subtype = _clean_text(raw_acc.get("subtype"))
        display_name = format_synced_account_name(
            connector_name=connector_name,
            account_name=raw_acc.get("name"),
            marketing_name=raw_acc.get("marketingName"),
        )

        account = session.exec(
            select(Account).where(
                Account.user_id == pluggy_item.user_id,
                Account.pluggy_account_id == pluggy_account_id,
            )
        ).first()

        if account is None:
            account = Account(
                user_id=pluggy_item.user_id,
                bank_name=display_name,
                balance=balance,
                bank_id=bank.id if bank else None,
                pluggy_account_id=pluggy_account_id,
                pluggy_item_id=pluggy_item.pluggy_item_id,
                account_subtype=account_subtype,
                last_synced_at=now,
                created_at=now,
                updated_at=now,
            )
        else:
            # Espelho fiel à Pluggy em toda sincronização
            account.bank_name = display_name
            account.balance = balance
            account.bank_id = bank.id if bank else None
            account.pluggy_item_id = pluggy_item.pluggy_item_id
            account.account_subtype = account_subtype
            account.last_synced_at = now
            account.updated_at = now

        session.add(account)
        synced_accounts.append(account)

    synced_credit_cards: list[CreditCard] = []
    seen_credit_ids: set[str] = set()
    for raw_card in credit_accounts:
        raw_card_id = raw_card.get("id")
        if raw_card_id is None or not str(raw_card_id).strip():
            continue
        pluggy_card_id = str(raw_card_id).strip()
        seen_credit_ids.add(pluggy_card_id)
        parsed_card_balance = _parse_optional_float(raw_card.get("balance"))
        card_balance = parsed_card_balance if parsed_card_balance is not None else 0.0
        raw_credit_data = raw_card.get("creditData")
        credit_data = raw_credit_data if isinstance(raw_credit_data, dict) else {}
        card_name = format_synced_account_name(
            connector_name=connector_name,
            account_name=raw_card.get("name"),
            marketing_name=raw_card.get("marketingName"),
            default_name="Cartão de Crédito",
        )
        credit_limit = _parse_optional_float(credit_data.get("creditLimit"))
        available_credit_limit = _parse_optional_float(credit_data.get("availableCreditLimit"))
        due_date = _parse_pluggy_date(credit_data.get("balanceDueDate"))
        close_date = _parse_pluggy_date(credit_data.get("balanceCloseDate"))

        credit_card = session.exec(
            select(CreditCard).where(
                CreditCard.user_id == pluggy_item.user_id,
                CreditCard.pluggy_account_id == pluggy_card_id,
            )
        ).first()

        if credit_card is None:
            credit_card = CreditCard(
                user_id=pluggy_item.user_id,
                bank_id=bank.id if bank else None,
                pluggy_account_id=pluggy_card_id,
                pluggy_item_id=pluggy_item.pluggy_item_id,
                name=card_name,
                balance=card_balance,
                credit_limit=credit_limit,
                available_credit_limit=available_credit_limit,
                balance_due_date=due_date,
                balance_close_date=close_date,
                last_synced_at=now,
                created_at=now,
                updated_at=now,
            )
        else:
            credit_card.bank_id = bank.id if bank else None
            credit_card.pluggy_item_id = pluggy_item.pluggy_item_id
            credit_card.name = card_name
            credit_card.balance = card_balance
            credit_card.credit_limit = credit_limit
            credit_card.available_credit_limit = available_credit_limit
            credit_card.balance_due_date = due_date
            credit_card.balance_close_date = close_date
            credit_card.last_synced_at = now
            credit_card.updated_at = now

        session.add(credit_card)
        synced_credit_cards.append(credit_card)

    existing_item_cards = session.exec(
        select(CreditCard).where(
            CreditCard.user_id == pluggy_item.user_id,
            CreditCard.pluggy_item_id == pluggy_item.pluggy_item_id,
        )
    ).all()
    for persisted_card in existing_item_cards:
        if persisted_card.pluggy_account_id not in seen_credit_ids:
            session.delete(persisted_card)

    pluggy_item.last_synced_at = now
    pluggy_item.last_sync_status = "ok"
    pluggy_item.last_sync_error = None
    pluggy_item.updated_at = now
    session.add(pluggy_item)
    session.commit()

    for account in synced_accounts:
        session.refresh(account)
    for credit_card in synced_credit_cards:
        session.refresh(credit_card)
    session.refresh(pluggy_item)
    return {"accounts": synced_accounts, "credit_cards": synced_credit_cards}


def sync_user_accounts(
    session: Session,
    user_id: int,
    client: PluggyClient,
    *,
    only_if_stale: bool = False,
    ttl_seconds: int | None = None,
) -> dict[str, Any]:
    """Sincroniza os PluggyItems do usuário; registra falhas por item sem abortar o lote."""
    effective_ttl = settings.PLUGGY_SYNC_TTL_SECONDS if ttl_seconds is None else ttl_seconds
    items = list(
        session.exec(
            select(PluggyItem)
            .where(PluggyItem.user_id == user_id)
            .order_by(PluggyItem.id)
        ).all()
    )

    synced_items = 0
    synced_accounts = 0
    synced_credit_cards = 0
    errors: list[dict[str, str]] = []
    now = utc_now()

    for item in items:
        if only_if_stale and item.last_synced_at is not None:
            elapsed = (now - item.last_synced_at).total_seconds()
            if elapsed < effective_ttl:
                continue

        item_db_id = item.id
        pluggy_item_id = item.pluggy_item_id
        try:
            synced = sync_pluggy_item(session, item, client)
            synced_items += 1
            synced_accounts += len(synced["accounts"])
            synced_credit_cards += len(synced["credit_cards"])
        except PluggyError as exc:
            session.rollback()
            persisted_item = session.get(PluggyItem, item_db_id) if item_db_id is not None else None
            if persisted_item is not None:
                persisted_item.last_sync_status = "error"
                persisted_item.last_sync_error = str(exc)[:500]
                persisted_item.updated_at = utc_now()
                session.add(persisted_item)
                session.commit()
            errors.append({"pluggy_item_id": pluggy_item_id, "error": str(exc)})

    return {
        "synced_items": synced_items,
        "synced_accounts": synced_accounts,
        "synced_credit_cards": synced_credit_cards,
        "errors": errors,
    }


def sync_user_accounts_if_needed(
    session: Session,
    user: User,
    client: PluggyClient | None,
) -> None:
    """Hook de borda para GET /accounts: dispara auto-sync apenas com flag e itens stale."""
    if client is None or user.id is None:
        return
    if not is_feature_enabled(session, user.id, FeatureFlag.PLUGGY_SYNC):
        return
    sync_user_accounts(session, user.id, client, only_if_stale=True)


def sync_pluggy_item_transactions(
    session: Session,
    pluggy_item: PluggyItem,
    client: PluggyClient,
    *,
    lookback_days: int = 30,
    overlap_days: int = 2,
    today_brt: DateType | None = None,
) -> int:
    """Sincroniza saídas BANK e CREDIT de um PluggyItem para `pluggy_transactions` (Inbox)."""
    accounts = list(
        session.exec(
            select(Account).where(
                Account.user_id == pluggy_item.user_id,
                Account.pluggy_item_id == pluggy_item.pluggy_item_id,
            )
        ).all()
    )
    credit_cards = list(
        session.exec(
            select(CreditCard).where(
                CreditCard.user_id == pluggy_item.user_id,
                CreditCard.pluggy_item_id == pluggy_item.pluggy_item_id,
            )
        ).all()
    )

    sources: list[tuple[str, str, str]] = []
    seen_account_ids: set[str] = set()
    for acc in accounts:
        if not acc.pluggy_account_id or acc.pluggy_account_id in seen_account_ids:
            continue
        seen_account_ids.add(acc.pluggy_account_id)
        label = _clean_text(acc.custom_name) or _clean_text(acc.bank_name) or "Conta"
        sources.append((acc.pluggy_account_id, "BANK", label))

    for card in credit_cards:
        if not card.pluggy_account_id or card.pluggy_account_id in seen_account_ids:
            continue
        seen_account_ids.add(card.pluggy_account_id)
        label = _clean_text(card.custom_name) or _clean_text(card.name) or "Cartão de Crédito"
        sources.append((card.pluggy_account_id, "CREDIT", label))

    resolved_today = today_brt or datetime.now(_BRT_TZ).date()
    date_from: str | None = None
    created_at_from: str | None = None
    if pluggy_item.last_transactions_synced_at is None:
        date_from = (resolved_today - timedelta(days=lookback_days)).isoformat()
    else:
        cursor_dt = pluggy_item.last_transactions_synced_at - timedelta(days=overlap_days)
        created_at_from = cursor_dt.strftime("%Y-%m-%dT%H:%M:%S.000Z")

    now = utc_now()
    synced_count = 0

    for pluggy_account_id, account_type, account_name in sources:
        raw_transactions = client.list_transactions(
            pluggy_account_id,
            created_at_from=created_at_from,
            date_from=date_from,
        )
        for raw_tx in raw_transactions:
            raw_tx_id = raw_tx.get("id")
            if raw_tx_id is None or not str(raw_tx_id).strip():
                continue
            pluggy_tx_id = str(raw_tx_id).strip()

            raw_amount = _parse_optional_decimal(raw_tx.get("amount"))
            if raw_amount is None:
                continue
            if not _is_expense_outflow(raw_tx, account_type, raw_amount):
                continue

            tx_dt = _parse_pluggy_local_datetime(raw_tx.get("date"))
            if tx_dt is None or tx_dt.date() > resolved_today:
                continue

            positive_amount = abs(raw_amount).quantize(Decimal("0.01"))
            if positive_amount <= 0:
                continue

            description = _clean_text(raw_tx.get("description"))
            description_raw = _clean_text(raw_tx.get("descriptionRaw"))
            currency_code = _clean_text(raw_tx.get("currencyCode")) or "BRL"
            pluggy_status = _clean_text(raw_tx.get("status"))
            tx_type = _clean_text(raw_tx.get("type"))
            op_type = _clean_text(raw_tx.get("operationType"))

            existing = session.exec(
                select(PluggyTransaction).where(
                    PluggyTransaction.user_id == pluggy_item.user_id,
                    PluggyTransaction.pluggy_transaction_id == pluggy_tx_id,
                )
            ).first()

            if existing is None:
                row = PluggyTransaction(
                    user_id=pluggy_item.user_id,
                    pluggy_transaction_id=pluggy_tx_id,
                    pluggy_item_id=pluggy_item.pluggy_item_id,
                    pluggy_account_id=pluggy_account_id,
                    account_type=account_type,
                    account_name=account_name,
                    description=description or description_raw or "Transação Pluggy",
                    description_raw=description_raw,
                    amount=positive_amount,
                    currency_code=currency_code,
                    date=tx_dt,
                    pluggy_status=pluggy_status,
                    transaction_type=tx_type,
                    operation_type=op_type,
                    review_status="pending",
                    imported_transaction_id=None,
                    created_at=now,
                    updated_at=now,
                )
                session.add(row)
            else:
                # Atualiza metadados brutos sem jamais sobrescrever review_status ou imported_transaction_id
                existing.account_name = account_name
                existing.description = description or description_raw or existing.description
                existing.description_raw = description_raw or existing.description_raw
                existing.amount = positive_amount
                existing.currency_code = currency_code
                existing.date = tx_dt
                existing.pluggy_status = pluggy_status
                existing.transaction_type = tx_type
                existing.operation_type = op_type
                existing.updated_at = now
                session.add(existing)

            synced_count += 1

    pluggy_item.last_transactions_synced_at = now
    pluggy_item.updated_at = now
    session.add(pluggy_item)
    session.commit()
    return synced_count


def sync_user_pending_transactions(
    session: Session,
    user_id: int,
    client: PluggyClient,
    *,
    only_if_stale: bool = False,
    ttl_seconds: int | None = None,
) -> dict[str, Any]:
    """Sincroniza transações pendentes para todos os PluggyItems do usuário; registra erros por item."""
    effective_ttl = settings.PLUGGY_SYNC_TTL_SECONDS if ttl_seconds is None else ttl_seconds
    items = list(
        session.exec(
            select(PluggyItem)
            .where(PluggyItem.user_id == user_id)
            .order_by(PluggyItem.id)
        ).all()
    )

    synced_items = 0
    synced_transactions = 0
    errors: list[dict[str, str]] = []
    now = utc_now()

    for item in items:
        if only_if_stale and item.last_transactions_synced_at is not None:
            elapsed = (now - item.last_transactions_synced_at).total_seconds()
            if elapsed < effective_ttl:
                continue

        pluggy_item_id = item.pluggy_item_id
        try:
            synced_transactions += sync_pluggy_item_transactions(session, item, client)
            synced_items += 1
        except PluggyError as exc:
            session.rollback()
            errors.append({"pluggy_item_id": pluggy_item_id, "error": str(exc)})

    return {
        "synced_items": synced_items,
        "synced_transactions": synced_transactions,
        "errors": errors,
    }


def sync_user_pending_transactions_if_needed(
    session: Session,
    user: User,
    client: PluggyClient | None,
) -> None:
    """Hook de borda para endpoints de Inbox: auto-sync apenas com flag e itens stale."""
    if client is None or user.id is None:
        return
    if not is_feature_enabled(session, user.id, FeatureFlag.PLUGGY_SYNC):
        return
    sync_user_pending_transactions(session, user.id, client, only_if_stale=True)

from typing import Any

from sqlmodel import Session, select

from app.config import settings
from app.feature_flags import FeatureFlag, is_feature_enabled
from app.models import Account, Bank, PluggyItem, User, utc_now
from app.services.pluggy_client import PluggyClient, PluggyError

_GENERIC_PROXY_CONNECTOR_NAMES = {"meupluggy", "meu pluggy"}


def _clean_text(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    normalized = " ".join(value.strip().split())
    return normalized or None


def _is_generic_proxy_name(name: str | None) -> bool:
    if not name:
        return False
    return name.strip().lower() in _GENERIC_PROXY_CONNECTOR_NAMES


def format_synced_account_name(
    connector_name: str | None,
    account_name: str | None,
    marketing_name: str | None,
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

    return acct_label or clean_connector or "Conta Bancária"


def upsert_pluggy_bank(session: Session, connector: dict[str, Any] | None) -> Bank | None:
    """Cria ou atualiza metadados visuais do banco na tabela `banks` sem `#` na cor."""
    if not isinstance(connector, dict) or not connector:
        return None

    name = _clean_text(connector.get("name"))
    raw_color = _clean_text(connector.get("primaryColor"))
    primary_color = raw_color.lstrip("#").strip() if raw_color else None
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
) -> list[Account]:
    """Sincroniza contas BANK de um PluggyItem como espelho fiel no banco local."""
    resolved_item = item_payload if item_payload is not None else client.get_item(pluggy_item.pluggy_item_id)
    bank_accounts = client.list_bank_accounts(pluggy_item.pluggy_item_id)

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
        pluggy_account_id = str(raw_acc["id"])
        balance = float(raw_acc.get("balance") or 0.0)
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
            account.last_synced_at = now
            account.updated_at = now

        session.add(account)
        synced_accounts.append(account)

    pluggy_item.last_synced_at = now
    pluggy_item.last_sync_status = "ok"
    pluggy_item.last_sync_error = None
    pluggy_item.updated_at = now
    session.add(pluggy_item)
    session.commit()

    for account in synced_accounts:
        session.refresh(account)
    session.refresh(pluggy_item)
    return synced_accounts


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
            accounts = sync_pluggy_item(session, item, client)
            synced_items += 1
            synced_accounts += len(accounts)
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

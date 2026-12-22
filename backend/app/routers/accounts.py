from collections import defaultdict

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlmodel import Session, select

from app.database import get_session
from app.feature_flags import FeatureFlag, require_feature
from app.models import Account, Bank, CreditCard, PluggyItem, User, utc_now
from app.schemas import (
    AccountCreate,
    AccountCreditCardSummary,
    AccountResponse,
    AccountsSyncResponse,
    AccountUpdate,
    PluggyConnectionCreate,
    PluggyConnectionResponse,
    PluggySyncErrorItem,
)
from app.security import get_current_user
from app.services.pluggy_client import PluggyClient, PluggyError, get_pluggy_client
from app.services.pluggy_sync import (
    sync_pluggy_item,
    sync_user_accounts,
    sync_user_accounts_if_needed,
)

router = APIRouter(prefix="/accounts", tags=["Accounts"])


def aggregate_credit_cards(cards: list[CreditCard]) -> AccountCreditCardSummary | None:
    """Agrega um ou mais cartões do mesmo PluggyItem em um único resumo para o card."""
    if not cards:
        return None
    total_balance = round(sum(float(card.balance or 0.0) for card in cards), 2)
    limits = [float(card.credit_limit) for card in cards if card.credit_limit is not None]
    available_limits = [
        float(card.available_credit_limit) for card in cards if card.available_credit_limit is not None
    ]
    due_dates = [card.balance_due_date for card in cards if card.balance_due_date is not None]
    close_dates = [card.balance_close_date for card in cards if card.balance_close_date is not None]

    return AccountCreditCardSummary(
        balance=total_balance,
        credit_limit=round(sum(limits), 2) if limits else None,
        available_credit_limit=round(sum(available_limits), 2) if available_limits else None,
        due_date=min(due_dates) if due_dates else None,
        close_date=min(close_dates) if close_dates else None,
        card_count=len(cards),
    )


def pick_primary_account_id(accounts: list[Account]) -> int | None:
    """Escolhe a conta BANK principal do item (prioriza CHECKING_ACCOUNT, depois menor id)."""
    if not accounts:
        return None
    checking_accounts = [
        acc for acc in accounts if acc.account_subtype == "CHECKING_ACCOUNT" and acc.id is not None
    ]
    if checking_accounts:
        return min(acc.id for acc in checking_accounts if acc.id is not None)
    valid_ids = [acc.id for acc in accounts if acc.id is not None]
    return min(valid_ids) if valid_ids else None


def build_account_response(
    account: Account,
    bank: Bank | None,
    *,
    credit_card: AccountCreditCardSummary | None = None,
) -> AccountResponse:
    """Mescla dados da conta com os metadados visuais do banco sem sobrescrever `account.id`."""
    return AccountResponse(
        id=account.id,
        user_id=account.user_id,
        bank_name=account.bank_name,
        balance=account.balance,
        bank_id=account.bank_id,
        name=bank.name if bank else None,
        primary_color=bank.primary_color if bank else None,
        institution_url=bank.institution_url if bank else None,
        institution_image_url=bank.institution_image_url if bank else None,
        pluggy_account_id=account.pluggy_account_id,
        pluggy_item_id=account.pluggy_item_id,
        account_type="bank",
        account_subtype=account.account_subtype,
        card_key=f"account-{account.id}",
        credit_card=credit_card,
        last_synced_at=account.last_synced_at,
        created_at=account.created_at,
        updated_at=account.updated_at,
    )


def build_credit_only_account_response(
    user_id: int,
    pluggy_item_id: str,
    cards: list[CreditCard],
    bank: Bank | None,
) -> AccountResponse:
    """Representa um item Pluggy apenas com cartão CREDIT (sem conta BANK e sem saldo falso)."""
    if len(cards) == 1:
        display_name = cards[0].name or (bank.name if bank else "Cartão de Crédito")
    else:
        display_name = f"{bank.name} - Cartões" if bank and bank.name else (cards[0].name or "Cartão de Crédito")
    synced_dates = [card.last_synced_at for card in cards if card.last_synced_at is not None]

    return AccountResponse(
        id=None,
        user_id=user_id,
        bank_name=display_name,
        balance=None,
        bank_id=bank.id if bank else cards[0].bank_id,
        name=bank.name if bank else None,
        primary_color=bank.primary_color if bank else None,
        institution_url=bank.institution_url if bank else None,
        institution_image_url=bank.institution_image_url if bank else None,
        pluggy_account_id=None,
        pluggy_item_id=pluggy_item_id,
        account_type="credit_only",
        account_subtype="CREDIT_CARD",
        card_key=f"credit-item-{pluggy_item_id}",
        credit_card=aggregate_credit_cards(cards),
        last_synced_at=max(synced_dates) if synced_dates else None,
        created_at=min(card.created_at for card in cards),
        updated_at=max(card.updated_at for card in cards),
    )


def build_connection_response(item: PluggyItem) -> PluggyConnectionResponse:
    """Converte PluggyItem em PluggyConnectionResponse."""
    return PluggyConnectionResponse(
        id=item.id,
        pluggy_item_id=item.pluggy_item_id,
        connector_id=item.connector_id,
        connector_name=item.connector_name,
        last_synced_at=item.last_synced_at,
        last_sync_status=item.last_sync_status,
        last_sync_error=item.last_sync_error,
        created_at=item.created_at,
        updated_at=item.updated_at,
    )


def list_user_account_responses(session: Session, user_id: int) -> list[AccountResponse]:
    account_rows = session.exec(
        select(Account, Bank)
        .outerjoin(Bank, Account.bank_id == Bank.id)
        .where(Account.user_id == user_id)
        .order_by(Account.id)
    ).all()
    card_rows = session.exec(
        select(CreditCard, Bank)
        .outerjoin(Bank, CreditCard.bank_id == Bank.id)
        .where(CreditCard.user_id == user_id)
        .order_by(CreditCard.id)
    ).all()

    accounts_by_item: dict[str, list[Account]] = defaultdict(list)
    for account, _ in account_rows:
        if account.pluggy_item_id:
            accounts_by_item[account.pluggy_item_id].append(account)

    cards_by_item: dict[str, list[CreditCard]] = defaultdict(list)
    bank_by_item: dict[str, Bank | None] = {}
    for card, bank in card_rows:
        cards_by_item[card.pluggy_item_id].append(card)
        if card.pluggy_item_id not in bank_by_item or (bank_by_item[card.pluggy_item_id] is None and bank is not None):
            bank_by_item[card.pluggy_item_id] = bank

    primary_account_ids = {
        item_id: pick_primary_account_id(item_accounts)
        for item_id, item_accounts in accounts_by_item.items()
    }

    responses: list[AccountResponse] = []
    for account, bank in account_rows:
        credit_summary: AccountCreditCardSummary | None = None
        if account.pluggy_item_id and primary_account_ids.get(account.pluggy_item_id) == account.id:
            credit_summary = aggregate_credit_cards(cards_by_item.get(account.pluggy_item_id, []))
        responses.append(build_account_response(account, bank, credit_card=credit_summary))

    for item_id, item_cards in cards_by_item.items():
        if item_id not in accounts_by_item:
            responses.append(
                build_credit_only_account_response(
                    user_id=user_id,
                    pluggy_item_id=item_id,
                    cards=item_cards,
                    bank=bank_by_item.get(item_id),
                )
            )

    return responses


def resolve_or_create_bank(
    session: Session,
    bank_id: int | None,
    bank_name: str | None,
    primary_color: str | None,
) -> Bank | None:
    """
    Preserva o `primary_color` enviado pelo AddAccountPopUp usando a tabela `banks` existente,
    sem precisar alterar as colunas da tabela `accounts` no PostgreSQL de produção.
    """
    if bank_id is not None:
        return session.get(Bank, bank_id)

    if not primary_color:
        return None

    clean_color = primary_color.lstrip("#").strip()
    existing_bank = session.exec(
        select(Bank).where(
            Bank.name == bank_name,
            Bank.primary_color == clean_color,
        )
    ).first()
    if existing_bank:
        return existing_bank

    now = utc_now()
    new_bank = Bank(
        name=bank_name,
        primary_color=clean_color,
        created_at=now,
        updated_at=now,
    )
    session.add(new_bank)
    session.flush()
    return new_bank


def get_owned_account(session: Session, account_id: int, user_id: int) -> Account:
    account = session.exec(
        select(Account).where(Account.id == account_id, Account.user_id == user_id)
    ).first()
    if not account:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Account not found")
    return account


@router.get("", response_model=list[AccountResponse])
@router.get("/", response_model=list[AccountResponse], include_in_schema=False)
def list_accounts(
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
    pluggy_client: PluggyClient | None = Depends(get_pluggy_client),
) -> list[AccountResponse]:
    sync_user_accounts_if_needed(session, current_user, pluggy_client)
    return list_user_account_responses(session, current_user.id)


@router.post("/sync", response_model=AccountsSyncResponse)
@router.post("/sync/", response_model=AccountsSyncResponse, include_in_schema=False)
def sync_accounts(
    session: Session = Depends(get_session),
    current_user: User = Depends(require_feature(FeatureFlag.PLUGGY_SYNC)),
    pluggy_client: PluggyClient | None = Depends(get_pluggy_client),
) -> AccountsSyncResponse:
    """Força sincronização imediata dos saldos BANK via Pluggy para o usuário."""
    if pluggy_client is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Pluggy integration is not configured on the server",
        )
    summary = sync_user_accounts(session, current_user.id, pluggy_client, only_if_stale=False)
    accounts = list_user_account_responses(session, current_user.id)
    return AccountsSyncResponse(
        synced_items=summary["synced_items"],
        synced_accounts=summary["synced_accounts"],
        synced_credit_cards=summary["synced_credit_cards"],
        errors=[PluggySyncErrorItem(**err) for err in summary["errors"]],
        accounts=accounts,
    )


@router.get("/connections", response_model=list[PluggyConnectionResponse])
@router.get("/connections/", response_model=list[PluggyConnectionResponse], include_in_schema=False)
def list_connections(
    session: Session = Depends(get_session),
    current_user: User = Depends(require_feature(FeatureFlag.PLUGGY_SYNC)),
) -> list[PluggyConnectionResponse]:
    items = session.exec(
        select(PluggyItem)
        .where(PluggyItem.user_id == current_user.id)
        .order_by(PluggyItem.id)
    ).all()
    return [build_connection_response(item) for item in items]


@router.post("/connections", response_model=PluggyConnectionResponse, status_code=status.HTTP_201_CREATED)
@router.post(
    "/connections/",
    response_model=PluggyConnectionResponse,
    status_code=status.HTTP_201_CREATED,
    include_in_schema=False,
)
def create_connection(
    payload: PluggyConnectionCreate,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_feature(FeatureFlag.PLUGGY_SYNC)),
    pluggy_client: PluggyClient | None = Depends(get_pluggy_client),
) -> PluggyConnectionResponse:
    existing = session.exec(
        select(PluggyItem).where(
            PluggyItem.user_id == current_user.id,
            PluggyItem.pluggy_item_id == payload.pluggy_item_id,
        )
    ).first()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Pluggy connection already registered for this user",
        )

    if pluggy_client is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Pluggy integration is not configured on the server",
        )

    try:
        item_payload = pluggy_client.get_item(payload.pluggy_item_id)
    except PluggyError as exc:
        if exc.status_code == status.HTTP_404_NOT_FOUND:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Pluggy item not found",
            ) from exc
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(exc),
        ) from exc

    now = utc_now()
    conn = PluggyItem(
        user_id=current_user.id,
        pluggy_item_id=payload.pluggy_item_id,
        created_at=now,
        updated_at=now,
    )
    session.add(conn)
    session.flush()

    try:
        sync_pluggy_item(session, conn, pluggy_client, item_payload=item_payload)
    except PluggyError as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(exc),
        ) from exc

    return build_connection_response(conn)


@router.delete("/connections/{connection_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_connection(
    connection_id: int,
    delete_accounts: bool = Query(default=False),
    session: Session = Depends(get_session),
    current_user: User = Depends(require_feature(FeatureFlag.PLUGGY_SYNC)),
) -> Response:
    conn = session.exec(
        select(PluggyItem).where(
            PluggyItem.id == connection_id,
            PluggyItem.user_id == current_user.id,
        )
    ).first()
    if conn is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Connection not found",
        )

    linked_accounts = session.exec(
        select(Account).where(
            Account.user_id == current_user.id,
            Account.pluggy_item_id == conn.pluggy_item_id,
        )
    ).all()

    now = utc_now()
    for account in linked_accounts:
        if delete_accounts:
            session.delete(account)
        else:
            account.pluggy_item_id = None
            account.pluggy_account_id = None
            account.updated_at = now
            session.add(account)

    linked_cards = session.exec(
        select(CreditCard).where(
            CreditCard.user_id == current_user.id,
            CreditCard.pluggy_item_id == conn.pluggy_item_id,
        )
    ).all()
    for card in linked_cards:
        session.delete(card)

    session.delete(conn)
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{account_id}", response_model=AccountResponse)
def get_account(
    account_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> AccountResponse:
    account = get_owned_account(session, account_id, current_user.id)
    bank = session.get(Bank, account.bank_id) if account.bank_id else None
    credit_summary: AccountCreditCardSummary | None = None
    if account.pluggy_item_id:
        sibling_accounts = list(
            session.exec(
                select(Account).where(
                    Account.user_id == current_user.id,
                    Account.pluggy_item_id == account.pluggy_item_id,
                )
            ).all()
        )
        if pick_primary_account_id(sibling_accounts) == account.id:
            item_cards = list(
                session.exec(
                    select(CreditCard).where(
                        CreditCard.user_id == current_user.id,
                        CreditCard.pluggy_item_id == account.pluggy_item_id,
                    )
                ).all()
            )
            credit_summary = aggregate_credit_cards(item_cards)
    return build_account_response(account, bank, credit_card=credit_summary)


@router.post("", response_model=AccountResponse, status_code=status.HTTP_201_CREATED)
@router.post("/", response_model=AccountResponse, status_code=status.HTTP_201_CREATED, include_in_schema=False)
def create_account(
    payload: AccountCreate,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> AccountResponse:
    bank = resolve_or_create_bank(
        session=session,
        bank_id=payload.bank_id,
        bank_name=payload.bank_name,
        primary_color=payload.primary_color,
    )
    now = utc_now()
    account = Account(
        user_id=current_user.id,
        bank_name=payload.bank_name,
        balance=payload.balance,
        bank_id=bank.id if bank else payload.bank_id,
        created_at=now,
        updated_at=now,
    )
    session.add(account)
    session.commit()
    session.refresh(account)
    return build_account_response(account, bank)


@router.put("/{account_id}", response_model=AccountResponse)
@router.patch("/{account_id}", response_model=AccountResponse, include_in_schema=False)
def update_account(
    account_id: int,
    payload: AccountUpdate,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> AccountResponse:
    account = get_owned_account(session, account_id, current_user.id)

    if payload.bank_name is not None:
        account.bank_name = payload.bank_name
    if payload.balance is not None:
        account.balance = payload.balance

    bank: Bank | None = None
    if payload.bank_id is not None or payload.primary_color is not None:
        bank = resolve_or_create_bank(
            session=session,
            bank_id=payload.bank_id,
            bank_name=account.bank_name,
            primary_color=payload.primary_color,
        )
        account.bank_id = bank.id if bank else payload.bank_id
    elif account.bank_id:
        bank = session.get(Bank, account.bank_id)

    account.updated_at = utc_now()
    session.add(account)
    session.commit()
    session.refresh(account)
    return build_account_response(account, bank)


@router.delete("/{account_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_account(
    account_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> Response:
    account = get_owned_account(session, account_id, current_user.id)
    session.delete(account)
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)

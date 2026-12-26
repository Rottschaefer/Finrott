from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import desc
from sqlmodel import Session, select

from app.database import get_session
from app.feature_flags import FeatureFlag, require_feature
from app.models import PluggyTransaction, Transaction, TransactionItem, User, utc_now
from app.routers.transactions import (
    get_owned_transaction,
    get_owned_transaction_items,
    seed_standalone_transaction_item_if_needed,
    serialize_transaction_with_items,
)
from app.schemas import (
    PendingApproveInput,
    PendingAttachInput,
    PendingBundleInput,
    PendingIgnoreInput,
    PendingIgnoreResponse,
    PendingTransactionResponse,
    PendingTransactionsSummaryResponse,
    PendingTransactionsSyncResponse,
    PluggySyncErrorItem,
    TransactionWithItemsResponse,
)
from app.security import get_current_user
from app.services.pluggy_client import PluggyClient, get_pluggy_client
from app.services.pluggy_sync import (
    sync_user_pending_transactions,
    sync_user_pending_transactions_if_needed,
)

router = APIRouter(
    prefix="/transactions/pending",
    tags=["Pending Transactions"],
    dependencies=[Depends(require_feature(FeatureFlag.PLUGGY_SYNC))],
)


def _serialize_pending(row: PluggyTransaction) -> PendingTransactionResponse:
    return PendingTransactionResponse(
        id=row.id or 0,
        pluggy_transaction_id=row.pluggy_transaction_id,
        pluggy_item_id=row.pluggy_item_id,
        pluggy_account_id=row.pluggy_account_id,
        account_type=row.account_type,
        account_name=row.account_name,
        description=row.description,
        description_raw=row.description_raw,
        amount=float(row.amount),
        currency_code=row.currency_code,
        date=row.date,
        pluggy_status=row.pluggy_status,
        operation_type=row.operation_type,
        review_status=row.review_status,
        imported_transaction_id=row.imported_transaction_id,
    )


def _get_owned_pending_rows(
    session: Session,
    user_id: int,
    pending_ids: list[int],
) -> list[PluggyTransaction]:
    unique_ids = list(dict.fromkeys(pending_ids))
    rows = list(
        session.exec(
            select(PluggyTransaction).where(
                PluggyTransaction.user_id == user_id,
                PluggyTransaction.id.in_(unique_ids),
            )
        ).all()
    )
    rows_by_id = {row.id: row for row in rows if row.id is not None}
    if len(rows_by_id) != len(unique_ids):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Pending transaction not found",
        )
    ordered = [rows_by_id[pid] for pid in unique_ids]
    for row in ordered:
        if row.review_status != "pending":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Pending transaction has already been reviewed",
            )
    return ordered


def _list_pending_rows(session: Session, user_id: int) -> list[PluggyTransaction]:
    return list(
        session.exec(
            select(PluggyTransaction)
            .where(
                PluggyTransaction.user_id == user_id,
                PluggyTransaction.review_status == "pending",
            )
            .order_by(desc(PluggyTransaction.date), desc(PluggyTransaction.id))
        ).all()
    )


@router.get("/summary", response_model=PendingTransactionsSummaryResponse)
def get_pending_summary(
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
    pluggy_client: PluggyClient | None = Depends(get_pluggy_client),
) -> PendingTransactionsSummaryResponse:
    """Retorna contagem e soma das transações pendentes do Inbox (com auto-sync se stale)."""
    sync_user_pending_transactions_if_needed(session, current_user, pluggy_client)
    rows = _list_pending_rows(session, current_user.id)
    total = sum((Decimal(str(r.amount)) for r in rows), Decimal("0.00"))
    return PendingTransactionsSummaryResponse(
        pending_count=len(rows),
        total_amount=float(total.quantize(Decimal("0.01"))),
    )


@router.get("", response_model=list[PendingTransactionResponse])
@router.get("/", response_model=list[PendingTransactionResponse], include_in_schema=False)
def list_pending_transactions(
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
    pluggy_client: PluggyClient | None = Depends(get_pluggy_client),
) -> list[PendingTransactionResponse]:
    """Lista todas as transações Pluggy pendentes de revisão do usuário autenticado."""
    sync_user_pending_transactions_if_needed(session, current_user, pluggy_client)
    rows = _list_pending_rows(session, current_user.id)
    return [_serialize_pending(r) for r in rows]


@router.post("/sync", response_model=PendingTransactionsSyncResponse)
def force_sync_pending_transactions(
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
    pluggy_client: PluggyClient | None = Depends(get_pluggy_client),
) -> PendingTransactionsSyncResponse:
    """Força a sincronização imediata de transações Pluggy para o Inbox."""
    if pluggy_client is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Pluggy client is not configured",
        )
    result = sync_user_pending_transactions(
        session,
        current_user.id,
        pluggy_client,
        only_if_stale=False,
    )
    pending_rows = _list_pending_rows(session, current_user.id)
    return PendingTransactionsSyncResponse(
        synced_items=result["synced_items"],
        synced_transactions=result["synced_transactions"],
        pending_count=len(pending_rows),
        errors=[PluggySyncErrorItem(**err) for err in result["errors"]],
    )


@router.post(
    "/{pending_id}/approve",
    response_model=TransactionWithItemsResponse,
    status_code=status.HTTP_201_CREATED,
)
def approve_pending_transaction(
    pending_id: int,
    payload: PendingApproveInput,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> TransactionWithItemsResponse:
    """Importa 1 transação pendente para `transactions` (permitindo editar valor/descrição/data/categoria)."""
    ptx = _get_owned_pending_rows(session, current_user.id, [pending_id])[0]
    now = utc_now()

    tx = Transaction(
        pluggy_id=ptx.pluggy_transaction_id,
        description=payload.description,
        currency_code=ptx.currency_code or "BRL",
        amount=payload.amount,
        date=payload.date,
        category=payload.category,
        category_id=payload.category_id,
        account_pluggy_id=ptx.pluggy_account_id,
        status=ptx.pluggy_status,
        transaction_type=ptx.transaction_type,
        user_id=current_user.id,
        created_at=now,
        updated_at=now,
    )
    session.add(tx)
    session.flush()

    item = TransactionItem(
        user_id=current_user.id,
        transaction_id=tx.id,
        pluggy_transaction_id=ptx.id,
        description=payload.description,
        amount=payload.amount,
        date=payload.date,
        created_at=now,
        updated_at=now,
    )
    session.add(item)

    ptx.review_status = "imported"
    ptx.imported_transaction_id = tx.id
    ptx.updated_at = now
    session.add(ptx)

    session.commit()
    session.refresh(tx)
    items = get_owned_transaction_items(session, current_user.id, tx.id)
    return serialize_transaction_with_items(tx, items=items)


@router.post("/ignore", response_model=PendingIgnoreResponse)
def ignore_pending_transactions(
    payload: PendingIgnoreInput,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> PendingIgnoreResponse:
    """Marca uma ou mais transações pendentes como ignoradas (não voltam nos próximos syncs)."""
    rows = _get_owned_pending_rows(session, current_user.id, payload.pending_ids)
    now = utc_now()
    for ptx in rows:
        ptx.review_status = "ignored"
        ptx.updated_at = now
        session.add(ptx)
    session.commit()
    return PendingIgnoreResponse(ignored_count=len(rows))


@router.post(
    "/bundle",
    response_model=TransactionWithItemsResponse,
    status_code=status.HTTP_201_CREATED,
)
def bundle_pending_transactions(
    payload: PendingBundleInput,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> TransactionWithItemsResponse:
    """Agrupa N transações pendentes (+ itens manuais opcionais) em um único pacote em `transactions`."""
    rows = _get_owned_pending_rows(session, current_user.id, payload.pending_ids)
    now = utc_now()

    sum_pluggy = sum((Decimal(str(r.amount)) for r in rows), Decimal("0.00"))
    sum_manual = sum((m.amount for m in payload.manual_items), Decimal("0.00"))
    total_amount = (
        payload.amount
        if payload.amount is not None
        else (sum_pluggy + sum_manual).quantize(Decimal("0.01"))
    )

    tx = Transaction(
        description=payload.description,
        currency_code="BRL",
        amount=total_amount,
        date=payload.date,
        category=payload.category,
        category_id=payload.category_id,
        user_id=current_user.id,
        created_at=now,
        updated_at=now,
    )
    session.add(tx)
    session.flush()

    for ptx in rows:
        session.add(
            TransactionItem(
                user_id=current_user.id,
                transaction_id=tx.id,
                pluggy_transaction_id=ptx.id,
                description=ptx.description or ptx.description_raw or "Item Pluggy",
                amount=Decimal(str(ptx.amount)).quantize(Decimal("0.01")),
                date=ptx.date,
                created_at=now,
                updated_at=now,
            )
        )
        ptx.review_status = "imported"
        ptx.imported_transaction_id = tx.id
        ptx.updated_at = now
        session.add(ptx)

    for manual in payload.manual_items:
        session.add(
            TransactionItem(
                user_id=current_user.id,
                transaction_id=tx.id,
                pluggy_transaction_id=None,
                description=manual.description,
                amount=manual.amount,
                date=manual.date or payload.date,
                created_at=now,
                updated_at=now,
            )
        )

    session.commit()
    session.refresh(tx)
    items = get_owned_transaction_items(session, current_user.id, tx.id)
    return serialize_transaction_with_items(tx, items=items)


@router.post("/attach", response_model=TransactionWithItemsResponse)
def attach_pending_transactions(
    payload: PendingAttachInput,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> TransactionWithItemsResponse:
    """Anexa transações pendentes a uma transação existente, preservando o gasto original como item #1."""
    target_tx = get_owned_transaction(session, payload.target_transaction_id, current_user.id)
    rows = _get_owned_pending_rows(session, current_user.id, payload.pending_ids)
    now = utc_now()

    seed_standalone_transaction_item_if_needed(session, target_tx, now)

    for ptx in rows:
        session.add(
            TransactionItem(
                user_id=current_user.id,
                transaction_id=target_tx.id,
                pluggy_transaction_id=ptx.id,
                description=ptx.description or ptx.description_raw or "Item Pluggy",
                amount=Decimal(str(ptx.amount)).quantize(Decimal("0.01")),
                date=ptx.date,
                created_at=now,
                updated_at=now,
            )
        )
        ptx.review_status = "imported"
        ptx.imported_transaction_id = target_tx.id
        ptx.updated_at = now
        session.add(ptx)

    session.flush()
    all_items = get_owned_transaction_items(session, current_user.id, target_tx.id)
    target_tx.amount = sum(
        (Decimal(str(i.amount)) for i in all_items),
        Decimal("0.00"),
    ).quantize(Decimal("0.01"))
    target_tx.updated_at = now
    session.add(target_tx)

    session.commit()
    session.refresh(target_tx)
    refreshed_items = get_owned_transaction_items(session, current_user.id, target_tx.id)
    return serialize_transaction_with_items(target_tx, items=refreshed_items)

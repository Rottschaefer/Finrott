from datetime import datetime
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import desc, func
from sqlmodel import Session, select

from app.database import get_session
from app.models import PluggyTransaction, Transaction, TransactionItem, User, utc_now
from app.schemas import (
    AmountsPerCategoryResponse,
    CategoryAmountItem,
    TransactionBundleItemInput,
    TransactionBundleItemResponse,
    TransactionsBatchInput,
    TransactionsPerCategoryResponse,
    TransactionUpdateInput,
    TransactionWithItemsResponse,
)
from app.security import get_current_user

router = APIRouter(tags=["Transactions"])


def month_date_bounds(year: int, month: int) -> tuple[datetime, datetime]:
    """Calcula `[início_do_mês, início_do_próximo_mês)` — funciona igual em PostgreSQL e SQLite."""
    if month < 1 or month > 12:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Parâmetro `month` deve estar entre 1 e 12",
        )
    start = datetime(year, month, 1)
    end = datetime(year + 1, 1, 1) if month == 12 else datetime(year, month + 1, 1)
    return start, end


def get_owned_transaction(session: Session, transaction_id: int, user_id: int) -> Transaction:
    transaction = session.exec(
        select(Transaction).where(
            Transaction.id == transaction_id,
            Transaction.user_id == user_id,
        )
    ).first()
    if not transaction:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Transaction not found",
        )
    return transaction


def _items_count_map(session: Session, user_id: int, tx_ids: list[int]) -> dict[int, int]:
    if not tx_ids:
        return {}
    rows = session.exec(
        select(TransactionItem.transaction_id, func.count(TransactionItem.id))
        .where(
            TransactionItem.user_id == user_id,
            TransactionItem.transaction_id.in_(tx_ids),
        )
        .group_by(TransactionItem.transaction_id)
    ).all()
    return {int(tx_id): int(count) for tx_id, count in rows}


def serialize_bundle_item(item: TransactionItem) -> TransactionBundleItemResponse:
    return TransactionBundleItemResponse(
        id=item.id or 0,
        transaction_id=item.transaction_id,
        pluggy_transaction_id=item.pluggy_transaction_id,
        source="pluggy" if item.pluggy_transaction_id is not None else "manual",
        description=item.description,
        amount=float(item.amount),
        date=item.date,
        created_at=item.created_at,
    )


def get_owned_transaction_items(
    session: Session,
    user_id: int,
    transaction_id: int,
) -> list[TransactionItem]:
    return list(
        session.exec(
            select(TransactionItem)
            .where(
                TransactionItem.user_id == user_id,
                TransactionItem.transaction_id == transaction_id,
            )
            .order_by(TransactionItem.date, TransactionItem.id)
        ).all()
    )


def serialize_transaction_with_items(
    tx: Transaction,
    *,
    items_count: int = 0,
    items: list[TransactionItem] | None = None,
) -> TransactionWithItemsResponse:
    serialized_items = [serialize_bundle_item(i) for i in items] if items is not None else None
    resolved_count = len(serialized_items) if serialized_items is not None else items_count
    return TransactionWithItemsResponse(
        id=tx.id,
        pluggy_id=tx.pluggy_id,
        description=tx.description,
        currency_code=tx.currency_code,
        amount=float(tx.amount) if tx.amount is not None else None,
        date=tx.date,
        category=tx.category,
        category_id=tx.category_id,
        account_pluggy_id=tx.account_pluggy_id,
        status=tx.status,
        transaction_type=tx.transaction_type,
        merchant_business_name=tx.merchant_business_name,
        merchant_category=tx.merchant_category,
        user_id=tx.user_id,
        created_at=tx.created_at,
        updated_at=tx.updated_at,
        items_count=resolved_count,
        items=serialized_items,
    )


def seed_standalone_transaction_item_if_needed(
    session: Session,
    tx: Transaction,
    now: datetime,
) -> None:
    """Ao promover uma transação avulsa para pacote, preserva o lançamento original como item #1."""
    if tx.id is None:
        return
    existing = session.exec(
        select(TransactionItem.id).where(
            TransactionItem.user_id == tx.user_id,
            TransactionItem.transaction_id == tx.id,
        )
    ).first()
    if existing is not None:
        return
    original_amount = Decimal(str(tx.amount or 0)).quantize(Decimal("0.01"))
    if original_amount <= 0:
        return
    seed_item = TransactionItem(
        user_id=tx.user_id,
        transaction_id=tx.id,
        pluggy_transaction_id=None,
        description=tx.description or "Gasto original",
        amount=original_amount,
        date=tx.date or now,
        created_at=now,
        updated_at=now,
    )
    session.add(seed_item)
    session.flush()


@router.get("/transactions", response_model=list[TransactionWithItemsResponse])
@router.get("/transactions/", response_model=list[TransactionWithItemsResponse], include_in_schema=False)
def list_transactions(
    month: int | None = Query(default=None),
    year: int | None = Query(default=None),
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> list[TransactionWithItemsResponse]:
    statement = select(Transaction).where(Transaction.user_id == current_user.id)
    if month is not None and year is not None:
        start, end = month_date_bounds(year, month)
        statement = statement.where(Transaction.date >= start, Transaction.date < end)
    statement = statement.order_by(desc(Transaction.date), desc(Transaction.id))
    txs = list(session.exec(statement).all())
    counts = _items_count_map(session, current_user.id, [tx.id for tx in txs if tx.id is not None])
    return [serialize_transaction_with_items(tx, items_count=counts.get(tx.id or 0, 0)) for tx in txs]


@router.get("/transactions/{transaction_id}", response_model=TransactionWithItemsResponse)
def get_transaction(
    transaction_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> TransactionWithItemsResponse:
    tx = get_owned_transaction(session, transaction_id, current_user.id)
    items = get_owned_transaction_items(session, current_user.id, transaction_id)
    return serialize_transaction_with_items(tx, items=items)


@router.get(
    "/transactions/{transaction_id}/items",
    response_model=list[TransactionBundleItemResponse],
)
def list_transaction_items(
    transaction_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> list[TransactionBundleItemResponse]:
    get_owned_transaction(session, transaction_id, current_user.id)
    items = get_owned_transaction_items(session, current_user.id, transaction_id)
    return [serialize_bundle_item(item) for item in items]


@router.post(
    "/transactions/{transaction_id}/items",
    response_model=TransactionWithItemsResponse,
    status_code=status.HTTP_201_CREATED,
)
def add_transaction_item(
    transaction_id: int,
    payload: TransactionBundleItemInput,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> TransactionWithItemsResponse:
    """Adiciona um item manual a uma transação existente, promovendo-a para pacote se necessário."""
    tx = get_owned_transaction(session, transaction_id, current_user.id)
    now = utc_now()
    seed_standalone_transaction_item_if_needed(session, tx, now)

    new_item = TransactionItem(
        user_id=current_user.id,
        transaction_id=transaction_id,
        pluggy_transaction_id=None,
        description=payload.description,
        amount=payload.amount,
        date=payload.date or tx.date or now,
        created_at=now,
        updated_at=now,
    )
    session.add(new_item)
    session.flush()

    all_items = get_owned_transaction_items(session, current_user.id, transaction_id)
    tx.amount = sum((Decimal(str(i.amount)) for i in all_items), Decimal("0.00")).quantize(Decimal("0.01"))
    tx.updated_at = now
    session.add(tx)
    session.commit()
    session.refresh(tx)
    refreshed_items = get_owned_transaction_items(session, current_user.id, transaction_id)
    return serialize_transaction_with_items(tx, items=refreshed_items)


@router.delete(
    "/transactions/{transaction_id}/items/{item_id}",
    response_model=TransactionWithItemsResponse,
)
def delete_transaction_item(
    transaction_id: int,
    item_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> TransactionWithItemsResponse:
    """Remove um sub-item de um pacote; reabre item da Pluggy como pending e recalcula o total."""
    tx = get_owned_transaction(session, transaction_id, current_user.id)
    all_items = get_owned_transaction_items(session, current_user.id, transaction_id)
    target_item = next((i for i in all_items if i.id == item_id), None)
    if target_item is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Transaction item not found",
        )
    if len(all_items) <= 1:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Não é possível remover o último item do pacote; exclua a transação.",
        )

    now = utc_now()
    if target_item.pluggy_transaction_id is not None:
        ptx = session.exec(
            select(PluggyTransaction).where(
                PluggyTransaction.id == target_item.pluggy_transaction_id,
                PluggyTransaction.user_id == current_user.id,
            )
        ).first()
        if ptx is not None:
            ptx.review_status = "pending"
            ptx.imported_transaction_id = None
            ptx.updated_at = now
            session.add(ptx)

    session.delete(target_item)
    session.flush()

    remaining = get_owned_transaction_items(session, current_user.id, transaction_id)
    tx.amount = sum((Decimal(str(i.amount)) for i in remaining), Decimal("0.00")).quantize(Decimal("0.01"))
    tx.updated_at = now
    session.add(tx)
    session.commit()
    session.refresh(tx)
    return serialize_transaction_with_items(tx, items=remaining)


@router.post("/transactions", status_code=status.HTTP_201_CREATED)
@router.post("/transactions/", status_code=status.HTTP_201_CREATED, include_in_schema=False)
def create_transactions(
    payload: TransactionsBatchInput,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> Transaction | list[Transaction]:
    """
    Cria uma única transação (retornando o objeto) ou múltiplas em lote (retornando a lista),
    mantendo o mesmo contrato de `TransactionsController#create` do Rails.
    """
    now = utc_now()
    created: list[Transaction] = []

    for item in payload.transactions:
        tx = Transaction(
            pluggy_id=item.pluggy_id,
            description=item.description,
            currency_code=item.currency_code,
            amount=item.amount,
            date=item.date or now,
            category=item.category,
            category_id=item.category_id,
            account_pluggy_id=item.account_pluggy_id,
            status=item.status,
            transaction_type=item.transaction_type,
            merchant_business_name=item.merchant_business_name,
            merchant_category=item.merchant_category,
            user_id=current_user.id,
            created_at=now,
            updated_at=now,
        )
        session.add(tx)
        created.append(tx)

    session.commit()
    for tx in created:
        session.refresh(tx)

    return created[0] if len(created) == 1 else created


@router.put("/transactions/{transaction_id}", response_model=Transaction)
@router.patch("/transactions/{transaction_id}", response_model=Transaction, include_in_schema=False)
def update_transaction(
    transaction_id: int,
    payload: TransactionUpdateInput,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> Transaction:
    tx = get_owned_transaction(session, transaction_id, current_user.id)
    update_data = payload.model_dump(exclude_unset=True)
    for key, value in update_data.items():
        setattr(tx, key, value)
    tx.updated_at = utc_now()

    session.add(tx)
    session.commit()
    session.refresh(tx)
    return tx


@router.delete("/transactions/{transaction_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_transaction(
    transaction_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> Response:
    tx = get_owned_transaction(session, transaction_id, current_user.id)
    now = utc_now()
    linked_pluggy_rows = session.exec(
        select(PluggyTransaction).where(
            PluggyTransaction.user_id == current_user.id,
            PluggyTransaction.imported_transaction_id == tx.id,
        )
    ).all()
    for ptx in linked_pluggy_rows:
        ptx.review_status = "ignored"
        ptx.imported_transaction_id = None
        ptx.updated_at = now
        session.add(ptx)

    session.delete(tx)
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/categories/transactions", response_model=AmountsPerCategoryResponse)
@router.get("/categories/transactions/", response_model=AmountsPerCategoryResponse, include_in_schema=False)
def get_amounts_per_category(
    month: int = Query(...),
    year: int = Query(...),
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> AmountsPerCategoryResponse:
    """Soma os gastos por categoria no mês/ano filtrando por `current_user`."""
    start, end = month_date_bounds(year, month)
    total_col = func.sum(Transaction.amount).label("total_amount")

    statement = (
        select(Transaction.category_id, Transaction.category, total_col)
        .where(
            Transaction.user_id == current_user.id,
            Transaction.date >= start,
            Transaction.date < end,
        )
        .group_by(Transaction.category_id, Transaction.category)
        .having(func.sum(Transaction.amount) > 0)
        .order_by(desc(total_col))
    )
    rows = session.exec(statement).all()
    items = [
        CategoryAmountItem(
            category_id=category_id,
            category=category,
            total_amount=float(total_amount or 0),
        )
        for category_id, category, total_amount in rows
    ]
    return AmountsPerCategoryResponse(amountsPerCategory=items)


@router.get("/categories/transactions/{category_id}", response_model=TransactionsPerCategoryResponse)
def get_transactions_per_category(
    category_id: str,
    month: int = Query(...),
    year: int = Query(...),
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> TransactionsPerCategoryResponse:
    """Lista as transações de uma categoria específica no mês/ano filtrando por `current_user`."""
    start, end = month_date_bounds(year, month)
    statement = (
        select(Transaction)
        .where(
            Transaction.user_id == current_user.id,
            Transaction.category_id == category_id,
            Transaction.date >= start,
            Transaction.date < end,
        )
        .order_by(desc(Transaction.date), desc(Transaction.id))
    )
    txs = list(session.exec(statement).all())
    counts = _items_count_map(session, current_user.id, [tx.id for tx in txs if tx.id is not None])
    payload = [
        serialize_transaction_with_items(tx, items_count=counts.get(tx.id or 0, 0)).model_dump(
            exclude={"items"}
        )
        for tx in txs
    ]
    return TransactionsPerCategoryResponse(transactionsPerCategory=payload)

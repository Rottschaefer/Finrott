from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import desc, func
from sqlmodel import Session, select

from app.database import get_session
from app.models import Transaction, User, utc_now
from app.schemas import (
    AmountsPerCategoryResponse,
    CategoryAmountItem,
    TransactionsBatchInput,
    TransactionsPerCategoryResponse,
    TransactionUpdateInput,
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


def get_owned_transaction(session: Session, transaction_id: int, user_id_str: str) -> Transaction:
    transaction = session.exec(
        select(Transaction).where(
            Transaction.id == transaction_id,
            Transaction.user_id == user_id_str,
        )
    ).first()
    if not transaction:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Transaction not found",
        )
    return transaction


@router.get("/transactions", response_model=list[Transaction])
@router.get("/transactions/", response_model=list[Transaction], include_in_schema=False)
def list_transactions(
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> list[Transaction]:
    user_id_str = str(current_user.id)
    statement = (
        select(Transaction)
        .where(Transaction.user_id == user_id_str)
        .order_by(desc(Transaction.date), desc(Transaction.id))
    )
    return list(session.exec(statement).all())


@router.get("/transactions/{transaction_id}", response_model=Transaction)
def get_transaction(
    transaction_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> Transaction:
    return get_owned_transaction(session, transaction_id, str(current_user.id))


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
    user_id_str = str(current_user.id)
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
            user_id=user_id_str,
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
    tx = get_owned_transaction(session, transaction_id, str(current_user.id))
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
    tx = get_owned_transaction(session, transaction_id, str(current_user.id))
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
            Transaction.user_id == str(current_user.id),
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
            Transaction.user_id == str(current_user.id),
            Transaction.category_id == category_id,
            Transaction.date >= start,
            Transaction.date < end,
        )
        .order_by(desc(Transaction.date), desc(Transaction.id))
    )
    transactions = list(session.exec(statement).all())
    return TransactionsPerCategoryResponse(transactionsPerCategory=transactions)

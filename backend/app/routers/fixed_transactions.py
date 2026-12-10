from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import func
from sqlmodel import Session, select

from app.database import get_session
from app.models import FixedTransaction, User, utc_now
from app.schemas import FixedTransactionCreate, FixedTransactionUpdate
from app.security import get_current_user

router = APIRouter(tags=["Fixed Transactions"])


def get_owned_fixed_transaction(
    session: Session,
    fixed_id: int,
    user_id_str: str,
) -> FixedTransaction:
    fixed_tx = session.exec(
        select(FixedTransaction).where(
            FixedTransaction.id == fixed_id,
            FixedTransaction.user_id == user_id_str,
        )
    ).first()
    if not fixed_tx:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Fixed transaction not found",
        )
    return fixed_tx


@router.get("/fixed_transactions", response_model=list[FixedTransaction])
@router.get("/fixed_transactions/", response_model=list[FixedTransaction], include_in_schema=False)
def list_fixed_transactions(
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> list[FixedTransaction]:
    statement = select(FixedTransaction).where(
        FixedTransaction.user_id == str(current_user.id)
    )
    return list(session.exec(statement).all())


@router.get("/fixed_transactions/{fixed_id}", response_model=FixedTransaction)
def get_fixed_transaction(
    fixed_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> FixedTransaction:
    return get_owned_fixed_transaction(session, fixed_id, str(current_user.id))


@router.post("/fixed_transactions", response_model=FixedTransaction, status_code=status.HTTP_201_CREATED)
@router.post("/fixed_transactions/", response_model=FixedTransaction, status_code=status.HTTP_201_CREATED, include_in_schema=False)
def create_fixed_transaction(
    payload: FixedTransactionCreate,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> FixedTransaction:
    now = utc_now()
    fixed_tx = FixedTransaction(
        description=payload.description,
        amount=payload.amount,
        category=payload.category,
        date=payload.date,
        user_id=str(current_user.id),
        created_at=now,
        updated_at=now,
    )
    session.add(fixed_tx)
    session.commit()
    session.refresh(fixed_tx)
    return fixed_tx


@router.put("/fixed_transactions/{fixed_id}", response_model=FixedTransaction)
@router.patch("/fixed_transactions/{fixed_id}", response_model=FixedTransaction, include_in_schema=False)
def update_fixed_transaction(
    fixed_id: int,
    payload: FixedTransactionUpdate,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> FixedTransaction:
    fixed_tx = get_owned_fixed_transaction(session, fixed_id, str(current_user.id))
    update_data = payload.model_dump(exclude_unset=True)
    for key, value in update_data.items():
        setattr(fixed_tx, key, value)
    fixed_tx.updated_at = utc_now()

    session.add(fixed_tx)
    session.commit()
    session.refresh(fixed_tx)
    return fixed_tx


@router.delete("/fixed_transactions/{fixed_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_fixed_transaction(
    fixed_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> Response:
    fixed_tx = get_owned_fixed_transaction(session, fixed_id, str(current_user.id))
    session.delete(fixed_tx)
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/categories/fixed_transactions")
@router.get("/categories/fixed_transactions/", include_in_schema=False)
def get_fixed_transactions_amount(
    month: int | None = Query(default=None),
    year: int | None = Query(default=None),
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> dict[str, float]:
    """Soma todos os custos fixos do usuário autenticado (mesmo contrato `{ total_amount }`)."""
    _ = (month, year)
    total = session.exec(
        select(func.coalesce(func.sum(FixedTransaction.amount), 0.0)).where(
            FixedTransaction.user_id == str(current_user.id)
        )
    ).one()
    return {"total_amount": float(total or 0.0)}

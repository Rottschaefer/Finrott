from datetime import date, datetime
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import func, or_
from sqlmodel import Session, select

from app.database import get_session
from app.models import FixedTransaction, User, utc_now
from app.schemas import (
    FixedTransactionCreate,
    FixedTransactionScope,
    FixedTransactionUpdate,
    parse_month_start,
)
from app.security import get_current_user

router = APIRouter(tags=["Fixed Transactions"])


def prev_month(month_start: date) -> date:
    if month_start.month == 1:
        return date(month_start.year - 1, 12, 1)
    return date(month_start.year, month_start.month - 1, 1)


def next_month(month_start: date) -> date:
    if month_start.month == 12:
        return date(month_start.year + 1, 1, 1)
    return date(month_start.year, month_start.month + 1, 1)


def resolve_target_month(month: int | None, year: int | None) -> date | None:
    if (month is None) ^ (year is None):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Parâmetros `month` e `year` devem ser informados juntos",
        )
    if month is None or year is None:
        return None
    if month < 1 or month > 12:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Parâmetro `month` deve estar entre 1 e 12",
        )
    return date(year, month, 1)


def require_active_target_month(
    fixed_tx: FixedTransaction,
    month: int | None,
    year: int | None,
) -> date:
    target = resolve_target_month(month, year)
    if target is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Parâmetros `month` e `year` são obrigatórios para este escopo",
        )
    if not is_active_in_month(fixed_tx, target):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Despesa fixa não está ativa na competência informada",
        )
    return target


def derive_effective_from(raw_date: str | None, fallback_dt: datetime) -> date:
    if raw_date:
        try:
            parsed = parse_month_start(raw_date)
            if parsed is not None:
                return parsed
        except ValueError:
            pass
    return date(fallback_dt.year, fallback_dt.month, 1)


def is_active_in_month(fixed_tx: FixedTransaction, target: date) -> bool:
    starts_ok = fixed_tx.effective_from is None or fixed_tx.effective_from <= target
    ends_ok = fixed_tx.effective_until is None or fixed_tx.effective_until >= target
    return starts_ok and ends_ok


def active_in_month_clause(target: date):
    return (
        or_(
            FixedTransaction.effective_from.is_(None),
            FixedTransaction.effective_from <= target,
        ),
        or_(
            FixedTransaction.effective_until.is_(None),
            FixedTransaction.effective_until >= target,
        ),
    )


def ensure_series_id(fixed_tx: FixedTransaction) -> str:
    if not fixed_tx.series_id:
        fixed_tx.series_id = f"legacy-{fixed_tx.id}"
    return fixed_tx.series_id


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


def get_series_slices(
    session: Session,
    user_id_str: str,
    fixed_tx: FixedTransaction,
) -> list[FixedTransaction]:
    if not fixed_tx.series_id:
        return [fixed_tx]
    rows = list(
        session.exec(
            select(FixedTransaction)
            .where(
                FixedTransaction.user_id == user_id_str,
                FixedTransaction.series_id == fixed_tx.series_id,
            )
            .order_by(FixedTransaction.effective_from, FixedTransaction.id)
        ).all()
    )
    return rows or [fixed_tx]


def clone_fixed_slice(
    template: FixedTransaction,
    *,
    user_id_str: str,
    series_id: str,
    effective_from: date | None,
    effective_until: date | None,
    now: datetime,
    overrides: dict[str, object] | None = None,
) -> FixedTransaction:
    fields = {
        "description": template.description,
        "amount": template.amount,
        "category": template.category,
        "date": template.date,
    }
    if overrides:
        fields.update(overrides)
    return FixedTransaction(
        user_id=user_id_str,
        series_id=series_id,
        description=fields["description"],
        amount=fields["amount"],
        category=fields["category"],
        date=fields["date"],
        effective_from=effective_from,
        effective_until=effective_until,
        created_at=now,
        updated_at=now,
    )


@router.get("/fixed_transactions", response_model=list[FixedTransaction])
@router.get("/fixed_transactions/", response_model=list[FixedTransaction], include_in_schema=False)
def list_fixed_transactions(
    month: int | None = Query(default=None),
    year: int | None = Query(default=None),
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> list[FixedTransaction]:
    target = resolve_target_month(month, year)
    statement = select(FixedTransaction).where(
        FixedTransaction.user_id == str(current_user.id)
    )
    if target is not None:
        statement = statement.where(*active_in_month_clause(target))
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
    eff_from = payload.effective_from or derive_effective_from(payload.date, now)
    if payload.effective_until is not None and payload.effective_until < eff_from:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="effective_until não pode ser anterior a effective_from",
        )

    fixed_tx = FixedTransaction(
        description=payload.description,
        amount=payload.amount,
        category=payload.category,
        date=payload.date,
        series_id=uuid4().hex,
        effective_from=eff_from,
        effective_until=payload.effective_until,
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
    scope: FixedTransactionScope | None = Query(default=None),
    month: int | None = Query(default=None),
    year: int | None = Query(default=None),
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> FixedTransaction:
    user_id_str = str(current_user.id)
    fixed_tx = get_owned_fixed_transaction(session, fixed_id, user_id_str)
    now = utc_now()

    effective_scope: FixedTransactionScope = payload.scope or scope or "all"
    target_month_val = payload.month if payload.month is not None else month
    target_year_val = payload.year if payload.year is not None else year

    raw_updates = payload.model_dump(exclude_unset=True)
    has_explicit_end = "effective_until" in payload.model_fields_set
    content_fields = {
        k: v
        for k, v in raw_updates.items()
        if k not in {"scope", "month", "year", "effective_until"}
    }

    if effective_scope == "all":
        slices = get_series_slices(session, user_id_str, fixed_tx)
        for sl in slices:
            for key, value in content_fields.items():
                setattr(sl, key, value)
            sl.updated_at = now
            session.add(sl)

        surviving_slices = list(slices)
        if has_explicit_end:
            new_end = payload.effective_until
            dated_starts = [sl.effective_from for sl in slices if sl.effective_from is not None]
            min_start = min(dated_starts) if dated_starts else None
            if new_end is not None and min_start is not None and new_end < min_start:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail="effective_until não pode ser anterior ao início da série",
                )

            if new_end is not None:
                surviving_slices = []
                for sl in slices:
                    if sl.effective_from is not None and sl.effective_from > new_end:
                        session.delete(sl)
                    else:
                        if sl.effective_until is None or sl.effective_until > new_end:
                            sl.effective_until = new_end
                            session.add(sl)
                        surviving_slices.append(sl)
            elif surviving_slices:
                last_slice = surviving_slices[-1]
                last_slice.effective_until = None
                session.add(last_slice)

        session.commit()
        result_slice = fixed_tx if fixed_tx in surviving_slices else surviving_slices[-1]
        session.refresh(result_slice)
        return result_slice

    target = require_active_target_month(fixed_tx, target_month_val, target_year_val)
    series_id = ensure_series_id(fixed_tx)

    if effective_scope == "from_this_month":
        all_slices = get_series_slices(session, user_id_str, fixed_tx)
        future_slices = [
            sl
            for sl in all_slices
            if sl.id != fixed_tx.id and sl.effective_from is not None and sl.effective_from > target
        ]

        if has_explicit_end:
            if payload.effective_until is not None and payload.effective_until < target:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail="effective_until não pode ser anterior à competência selecionada",
                )
            inherited_end = payload.effective_until
        else:
            relevant = [fixed_tx, *future_slices]
            if any(sl.effective_until is None for sl in relevant):
                inherited_end = None
            else:
                inherited_end = max(sl.effective_until for sl in relevant if sl.effective_until is not None)

        for sl in future_slices:
            session.delete(sl)

        if fixed_tx.effective_from is not None and fixed_tx.effective_from < target:
            new_slice = clone_fixed_slice(
                fixed_tx,
                user_id_str=user_id_str,
                series_id=series_id,
                effective_from=target,
                effective_until=inherited_end,
                now=now,
                overrides=content_fields,
            )
            fixed_tx.effective_until = prev_month(target)
            fixed_tx.updated_at = now
            session.add(fixed_tx)
            session.add(new_slice)
            session.commit()
            session.refresh(new_slice)
            return new_slice

        for key, value in content_fields.items():
            setattr(fixed_tx, key, value)
        if fixed_tx.effective_from is None:
            fixed_tx.effective_from = target
        fixed_tx.effective_until = inherited_end
        fixed_tx.updated_at = now
        session.add(fixed_tx)
        session.commit()
        session.refresh(fixed_tx)
        return fixed_tx

    # effective_scope == "this_month"
    orig_from = fixed_tx.effective_from
    orig_until = fixed_tx.effective_until
    starts_at_target = orig_from == target
    ends_at_target = orig_until == target

    if starts_at_target and ends_at_target:
        for key, value in content_fields.items():
            setattr(fixed_tx, key, value)
        fixed_tx.updated_at = now
        session.add(fixed_tx)
        session.commit()
        session.refresh(fixed_tx)
        return fixed_tx

    if starts_at_target:
        tail_slice = clone_fixed_slice(
            fixed_tx,
            user_id_str=user_id_str,
            series_id=series_id,
            effective_from=next_month(target),
            effective_until=orig_until,
            now=now,
        )
        for key, value in content_fields.items():
            setattr(fixed_tx, key, value)
        fixed_tx.effective_until = target
        fixed_tx.updated_at = now
        session.add(fixed_tx)
        session.add(tail_slice)
        session.commit()
        session.refresh(fixed_tx)
        return fixed_tx

    # orig_from is None or orig_from < target
    target_slice = clone_fixed_slice(
        fixed_tx,
        user_id_str=user_id_str,
        series_id=series_id,
        effective_from=target,
        effective_until=target,
        now=now,
        overrides=content_fields,
    )
    if not ends_at_target:
        tail_slice = clone_fixed_slice(
            fixed_tx,
            user_id_str=user_id_str,
            series_id=series_id,
            effective_from=next_month(target),
            effective_until=orig_until,
            now=now,
        )
        session.add(tail_slice)

    fixed_tx.effective_until = prev_month(target)
    fixed_tx.updated_at = now
    session.add(fixed_tx)
    session.add(target_slice)
    session.commit()
    session.refresh(target_slice)
    return target_slice


@router.delete("/fixed_transactions/{fixed_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_fixed_transaction(
    fixed_id: int,
    scope: FixedTransactionScope = Query(default="all"),
    month: int | None = Query(default=None),
    year: int | None = Query(default=None),
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> Response:
    user_id_str = str(current_user.id)
    fixed_tx = get_owned_fixed_transaction(session, fixed_id, user_id_str)
    now = utc_now()

    if scope == "all":
        for sl in get_series_slices(session, user_id_str, fixed_tx):
            session.delete(sl)
        session.commit()
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    target = require_active_target_month(fixed_tx, month, year)
    series_id = ensure_series_id(fixed_tx)

    if scope == "from_this_month":
        all_slices = get_series_slices(session, user_id_str, fixed_tx)
        for sl in all_slices:
            if sl.id != fixed_tx.id and sl.effective_from is not None and sl.effective_from > target:
                session.delete(sl)

        if fixed_tx.effective_from is not None and fixed_tx.effective_from < target:
            fixed_tx.effective_until = prev_month(target)
            fixed_tx.updated_at = now
            session.add(fixed_tx)
        else:
            session.delete(fixed_tx)

        session.commit()
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    # scope == "this_month"
    orig_from = fixed_tx.effective_from
    orig_until = fixed_tx.effective_until
    starts_at_target = orig_from == target
    ends_at_target = orig_until == target

    if starts_at_target and ends_at_target:
        session.delete(fixed_tx)
    elif starts_at_target:
        fixed_tx.effective_from = next_month(target)
        fixed_tx.updated_at = now
        session.add(fixed_tx)
    elif ends_at_target:
        fixed_tx.effective_until = prev_month(target)
        fixed_tx.updated_at = now
        session.add(fixed_tx)
    else:
        tail_slice = clone_fixed_slice(
            fixed_tx,
            user_id_str=user_id_str,
            series_id=series_id,
            effective_from=next_month(target),
            effective_until=orig_until,
            now=now,
        )
        fixed_tx.effective_until = prev_month(target)
        fixed_tx.updated_at = now
        session.add(fixed_tx)
        session.add(tail_slice)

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
    """Soma os custos fixos ativos do usuário autenticado na competência `(month, year)`."""
    target = resolve_target_month(month, year)
    statement = select(func.coalesce(func.sum(FixedTransaction.amount), 0.0)).where(
        FixedTransaction.user_id == str(current_user.id)
    )
    if target is not None:
        statement = statement.where(*active_in_month_clause(target))
    total = session.exec(statement).one()
    return {"total_amount": float(total or 0.0)}

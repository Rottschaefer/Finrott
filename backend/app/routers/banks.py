from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlmodel import Session, select

from app.database import get_session
from app.models import Bank, User, utc_now
from app.schemas import BankPayload
from app.security import get_current_user

router = APIRouter(prefix="/banks", tags=["Banks"])


@router.get("", response_model=list[Bank])
@router.get("/", response_model=list[Bank], include_in_schema=False)
def list_banks(
    session: Session = Depends(get_session),
    _current_user: User = Depends(get_current_user),
) -> list[Bank]:
    return list(session.exec(select(Bank)).all())


@router.get("/{bank_id}", response_model=Bank)
def get_bank(
    bank_id: int,
    session: Session = Depends(get_session),
    _current_user: User = Depends(get_current_user),
) -> Bank:
    bank = session.get(Bank, bank_id)
    if not bank:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Bank not found")
    return bank


@router.post("", response_model=Bank, status_code=status.HTTP_201_CREATED)
@router.post("/", response_model=Bank, status_code=status.HTTP_201_CREATED, include_in_schema=False)
def create_bank(
    payload: BankPayload,
    session: Session = Depends(get_session),
    _current_user: User = Depends(get_current_user),
) -> Bank:
    now = utc_now()
    bank = Bank(
        name=payload.name,
        primary_color=payload.primary_color,
        institution_url=payload.institution_url,
        institution_image_url=payload.institution_image_url,
        created_at=now,
        updated_at=now,
    )
    session.add(bank)
    session.commit()
    session.refresh(bank)
    return bank


@router.put("/{bank_id}", response_model=Bank)
@router.patch("/{bank_id}", response_model=Bank, include_in_schema=False)
def update_bank(
    bank_id: int,
    payload: BankPayload,
    session: Session = Depends(get_session),
    _current_user: User = Depends(get_current_user),
) -> Bank:
    bank = session.get(Bank, bank_id)
    if not bank:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Bank not found")

    update_data = payload.model_dump(exclude_unset=True)
    for key, value in update_data.items():
        setattr(bank, key, value)
    bank.updated_at = utc_now()

    session.add(bank)
    session.commit()
    session.refresh(bank)
    return bank


@router.delete("/{bank_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_bank(
    bank_id: int,
    session: Session = Depends(get_session),
    _current_user: User = Depends(get_current_user),
) -> Response:
    bank = session.get(Bank, bank_id)
    if not bank:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Bank not found")
    session.delete(bank)
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)

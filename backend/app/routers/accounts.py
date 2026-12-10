from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlmodel import Session, select

from app.database import get_session
from app.models import Account, Bank, User, utc_now
from app.schemas import AccountCreate, AccountResponse, AccountUpdate
from app.security import get_current_user

router = APIRouter(prefix="/accounts", tags=["Accounts"])


def build_account_response(account: Account, bank: Bank | None) -> AccountResponse:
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
        created_at=account.created_at,
        updated_at=account.updated_at,
    )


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
) -> list[AccountResponse]:
    statement = (
        select(Account, Bank)
        .outerjoin(Bank, Account.bank_id == Bank.id)
        .where(Account.user_id == current_user.id)
    )
    rows = session.exec(statement).all()
    return [build_account_response(account, bank) for account, bank in rows]


@router.get("/{account_id}", response_model=AccountResponse)
def get_account(
    account_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> AccountResponse:
    account = get_owned_account(session, account_id, current_user.id)
    bank = session.get(Bank, account.bank_id) if account.bank_id else None
    return build_account_response(account, bank)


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

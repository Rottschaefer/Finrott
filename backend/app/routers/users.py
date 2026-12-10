from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func
from sqlmodel import Session, select

from app.database import get_session
from app.models import User, utc_now
from app.schemas import AuthResponse, UserCreate, UserPublic
from app.security import encode_token, get_current_user, hash_password

router = APIRouter(prefix="/users", tags=["Users"])


@router.post("", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
@router.post("/", response_model=AuthResponse, status_code=status.HTTP_201_CREATED, include_in_schema=False)
def create_user(
    payload: UserCreate,
    session: Session = Depends(get_session),
) -> AuthResponse:
    """Cadastra um novo usuário e retorna o token JWT."""
    normalized_email = payload.email.lower().strip()
    existing = session.exec(
        select(User).where(func.lower(User.email) == normalized_email)
    ).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=["Email já está em uso"],
        )

    now = utc_now()
    user = User(
        name=payload.name.strip(),
        email=normalized_email,
        password_digest=hash_password(payload.password),
        created_at=now,
        updated_at=now,
    )
    session.add(user)
    session.commit()
    session.refresh(user)

    token = encode_token(user.email)
    return AuthResponse(id=user.id, name=user.name, email=user.email, token=token)


@router.get("/me", response_model=UserPublic)
def get_me(current_user: User = Depends(get_current_user)) -> User:
    """Retorna os dados públicos do próprio usuário autenticado (sem expor outros usuários)."""
    return current_user

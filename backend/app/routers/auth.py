from fastapi import APIRouter, Body, Depends, HTTPException, Security, status
from sqlalchemy import func
from sqlmodel import Session, select

from app.database import get_session
from app.models import User
from app.schemas import AuthResponse, LoginRequest
from app.security import (
    authorization_header_scheme,
    encode_token,
    resolve_user_from_header,
    verify_password,
)

router = APIRouter(prefix="/auth", tags=["Auth"])


@router.post("/login", response_model=AuthResponse, status_code=status.HTTP_202_ACCEPTED)
@router.post("/login/", response_model=AuthResponse, status_code=status.HTTP_202_ACCEPTED, include_in_schema=False)
def login(
    payload: LoginRequest | None = Body(default=None),
    authorization: str | None = Security(authorization_header_scheme),
    session: Session = Depends(get_session),
) -> AuthResponse:
    """
    Autentica o usuário de duas formas (compatível com o LoginPage.js):
    1. Credenciais no body: `{ "auth": { "email": "...", "password": "..." } }`
    2. Sessão automática via header `Authorization` quando o body vier vazio `{}`.
    """
    if payload and payload.email and payload.password:
        normalized_email = payload.email.lower().strip()
        user = session.exec(
            select(User).where(func.lower(User.email) == normalized_email)
        ).first()
        if not user or not verify_password(payload.password, user.password_digest):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail={"message": "Incorrect email or password"},
            )
        token = encode_token(user.email)
        return AuthResponse(id=user.id, name=user.name, email=user.email, token=token)

    user_from_token = resolve_user_from_header(session, authorization)
    if user_from_token:
        token = encode_token(user_from_token.email)
        return AuthResponse(
            id=user_from_token.id,
            name=user_from_token.name,
            email=user_from_token.email,
            token=token,
        )

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail={"message": "Please log in"},
    )

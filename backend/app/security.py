from datetime import UTC, datetime, timedelta
import json
import warnings

import bcrypt
from fastapi import Depends, HTTPException, Security, status
from fastapi.security import APIKeyHeader
import jwt
from jwt.api_jws import PyJWS
from jwt.exceptions import DecodeError, InvalidTokenError
from sqlmodel import Session, select

from app.config import settings
from app.database import get_session
from app.models import User

ALGORITHM = "HS256"

authorization_header_scheme = APIKeyHeader(
    name="Authorization",
    scheme_name="Authorization",
    description="JWT token returned by POST /auth/login (accepts raw `<token>` or `Bearer <token>`).",
    auto_error=False,
)


def hash_password(password: str) -> str:
    """Gera hash bcrypt compatível com a coluna `password_digest`."""
    hashed = bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt())
    return hashed.decode("utf-8")


def verify_password(plain_password: str, password_digest: str) -> bool:
    """Valida senhas contra hashes bcrypt gerados pelo Python ($2b$) ou pelo Rails ($2a$)."""
    try:
        return bcrypt.checkpw(
            plain_password.encode("utf-8"),
            password_digest.encode("utf-8"),
        )
    except ValueError:
        return False


def encode_token(email: str) -> str:
    """Emite um JWT padrão com `sub` e data de expiração `exp`."""
    expires_at = datetime.now(UTC) + timedelta(days=settings.JWT_EXPIRATION_DAYS)
    payload = {
        "sub": email.lower().strip(),
        "exp": expires_at,
    }
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return jwt.encode(payload, settings.JWT_KEY, algorithm=ALGORITHM)


def extract_raw_token(authorization: str | None) -> str | None:
    """Aceita tanto `Authorization: <token>` (frontend atual) quanto `Authorization: Bearer <token>`."""
    if not authorization:
        return None
    cleaned = authorization.strip()
    if not cleaned:
        return None
    if cleaned.lower().startswith("bearer "):
        return cleaned[7:].strip() or None
    return cleaned


def decode_token_email(authorization: str | None) -> str | None:
    """
    Decodifica o e-mail do usuário a partir do JWT.
    Suporta:
    1. Tokens novos padrão FastAPI: `{"sub": "email@dominio.com", "exp": ...}`
    2. Tokens legados emitidos pelo Rails: string JSON pura `"email@dominio.com"`
    """
    token = extract_raw_token(authorization)
    if not token:
        return None

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            payload = jwt.decode(token, settings.JWT_KEY, algorithms=[ALGORITHM])
            if isinstance(payload, dict):
                subject = payload.get("sub") or payload.get("email")
                return subject.lower().strip() if isinstance(subject, str) else None
        except DecodeError:
            # Fallback para tokens legados do Rails cujo payload é uma string JSON pura
            try:
                verified = PyJWS().decode_complete(
                    token,
                    key=settings.JWT_KEY,
                    algorithms=[ALGORITHM],
                )
                legacy_payload = json.loads(verified["payload"].decode("utf-8"))
                if isinstance(legacy_payload, str) and "@" in legacy_payload:
                    return legacy_payload.lower().strip()
            except (InvalidTokenError, ValueError, UnicodeDecodeError):
                return None
        except InvalidTokenError:
            return None

    return None


def resolve_user_from_header(
    session: Session,
    authorization: str | None,
) -> User | None:
    """Busca o usuário correspondente ao header Authorization, ou None se inválido."""
    email = decode_token_email(authorization)
    if not email:
        return None
    return session.exec(select(User).where(User.email == email)).first()


def get_current_user(
    authorization: str | None = Security(authorization_header_scheme),
    session: Session = Depends(get_session),
) -> User:
    """Dependência FastAPI equivalente ao `before_action :authorized` do Rails."""
    user = resolve_user_from_header(session, authorization)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"message": "Please log in"},
        )
    return user

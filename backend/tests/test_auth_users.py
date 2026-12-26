import base64
import hashlib
import hmac
import json

import bcrypt
from fastapi.testclient import TestClient
from sqlmodel import Session

from app.config import settings
from app.models import User


def build_legacy_rails_jwt(email: str, secret: str) -> str:
    """Simula exatamente `JWT.encode(email, ENV['JWT_KEY'])` da gem `jwt` do Ruby."""

    def b64url(raw: bytes) -> str:
        return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")

    header = b64url(json.dumps({"alg": "HS256"}).encode("utf-8"))
    payload = b64url(json.dumps(email).encode("utf-8"))
    signing_input = f"{header}.{payload}".encode("ascii")
    signature = b64url(hmac.new(secret.encode("utf-8"), signing_input, hashlib.sha256).digest())
    return f"{header}.{payload}.{signature}"


def test_health_check(client: TestClient) -> None:
    response = client.get("/up")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_signup_and_login_flow(client: TestClient) -> None:
    # 1. Cadastro no formato enviado pelo SignUpPage.js ({ user: {...} })
    signup_res = client.post(
        "/users",
        json={"user": {"name": "Eduardo", "email": "EDUARDO@Finrott.com", "password": "senha123"}},
    )
    assert signup_res.status_code == 201
    data = signup_res.json()
    assert data["name"] == "Eduardo"
    assert data["email"] == "eduardo@finrott.com"
    assert "token" in data
    assert "password_digest" not in data

    # 2. E-mail duplicado (case-insensitive) deve retornar 422
    dup_res = client.post(
        "/users",
        json={"user": {"name": "Outro", "email": "eduardo@finrott.com", "password": "senha456"}},
    )
    assert dup_res.status_code == 422
    assert dup_res.json()["detail"] == ["Email já está em uso"]

    # 3. Login com senha ({ auth: {...} })
    login_res = client.post(
        "/auth/login",
        json={"auth": {"email": "eduardo@finrott.com", "password": "senha123"}},
    )
    assert login_res.status_code == 202
    token = login_res.json()["token"]

    # 4. Login automático com token puro no header Authorization (sem Bearer, igual ao front)
    auto_login_res = client.post("/auth/login", json={}, headers={"Authorization": token})
    assert auto_login_res.status_code == 202
    assert auto_login_res.json()["email"] == "eduardo@finrott.com"

    # 5. Também funciona com padrão Bearer <token>
    me_res = client.get("/users/me", headers={"Authorization": f"Bearer {token}"})
    assert me_res.status_code == 200
    assert me_res.json()["email"] == "eduardo@finrott.com"


def test_legacy_rails_bcrypt_and_raw_jwt_compatibility(
    client: TestClient,
    session: Session,
) -> None:
    """Garante compatibilidade com usuários e sessões já existentes no Postgres do Heroku."""
    rails_2a_digest = bcrypt.hashpw(
        b"senha_antiga_rails",
        bcrypt.gensalt(prefix=b"2a"),
    ).decode("utf-8")
    assert rails_2a_digest.startswith("$2a$")

    legacy_user = User(
        name="Usuário Legado",
        email="legado@finrott.com",
        password_digest=rails_2a_digest,
    )
    session.add(legacy_user)
    session.commit()

    # Senha antiga $2a$ valida normalmente
    login_res = client.post(
        "/auth/login",
        json={"auth": {"email": "legado@finrott.com", "password": "senha_antiga_rails"}},
    )
    assert login_res.status_code == 202

    # Token antigo salvo no localStorage (payload string pura do Ruby) continua autenticando
    legacy_jwt = build_legacy_rails_jwt("legado@finrott.com", settings.JWT_KEY)
    me_res = client.get("/users/me", headers={"Authorization": legacy_jwt})
    assert me_res.status_code == 200
    assert me_res.json()["name"] == "Usuário Legado"


def test_signup_password_and_name_policy_and_legacy_short_password_login(
    client: TestClient,
    session: Session,
) -> None:
    # Senha com menos de 8 caracteres deve ser rejeitada no cadastro com mensagem em pt-BR
    short_res = client.post(
        "/users",
        json={"user": {"name": "Novo", "email": "novo@finrott.com", "password": "1234567"}},
    )
    assert short_res.status_code == 422
    assert "mínimo 8 caracteres" in str(short_res.json()["detail"])

    # Nome composto apenas por espaços deve ser rejeitado
    ws_name_res = client.post(
        "/users",
        json={"user": {"name": "   ", "email": "espaco@finrott.com", "password": "password123"}},
    )
    assert ws_name_res.status_code == 422
    assert "mínimo 2 caracteres" in str(ws_name_res.json()["detail"])

    # Usuários legados com senha menor que 8 caracteres continuam conseguindo fazer login
    from app.security import hash_password

    legacy_short = User(
        name="Legado Curto",
        email="curto@finrott.com",
        password_digest=hash_password("123456"),
    )
    session.add(legacy_short)
    session.commit()

    login_res = client.post(
        "/auth/login",
        json={"auth": {"email": "curto@finrott.com", "password": "123456"}},
    )
    assert login_res.status_code == 202
    assert login_res.json()["email"] == "curto@finrott.com"


def test_rejects_unauthorized_requests(client: TestClient) -> None:
    assert client.get("/accounts").status_code == 401
    assert client.post("/auth/login", json={}).status_code == 401


def test_settings_requires_jwt_key(monkeypatch) -> None:
    from pydantic import ValidationError
    import pytest

    from app.config import Settings

    monkeypatch.delenv("JWT_KEY", raising=False)
    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_cors_allows_only_configured_origins(client: TestClient) -> None:
    allowed_prod = client.get("/up", headers={"Origin": "https://finrott.vercel.app"})
    assert allowed_prod.headers.get("access-control-allow-origin") == "https://finrott.vercel.app"

    allowed_local = client.get("/up", headers={"Origin": "http://localhost:3000"})
    assert allowed_local.headers.get("access-control-allow-origin") == "http://localhost:3000"

    disallowed = client.get("/up", headers={"Origin": "https://evil.example.com"})
    assert "access-control-allow-origin" not in disallowed.headers


def test_openapi_declares_authorization_security_scheme(client: TestClient) -> None:
    res = client.get("/openapi.json")
    assert res.status_code == 200
    spec = res.json()

    scheme = spec["components"]["securitySchemes"]["Authorization"]
    assert scheme["type"] == "apiKey"
    assert scheme["in"] == "header"
    assert scheme["name"] == "Authorization"

    me_get = spec["paths"]["/users/me"]["get"]
    assert me_get["security"] == [{"Authorization": []}]
    me_params = me_get.get("parameters", [])
    assert not any(p.get("name") == "Authorization" and p.get("in") == "header" for p in me_params)

    conn_post = spec["paths"]["/accounts/connections"]["post"]
    assert conn_post["security"] == [{"Authorization": []}]

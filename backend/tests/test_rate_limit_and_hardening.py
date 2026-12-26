import base64
import hashlib
import hmac
import json

from fastapi.testclient import TestClient
from pydantic import ValidationError
import pytest
from sqlmodel import Session

from app.config import Settings, settings
from app.database import get_session
from app.main import create_app
from app.rate_limit import InMemoryRateLimitStore


def _build_legacy_rails_jwt(email: str, secret: str) -> str:
    def b64url(raw: bytes) -> str:
        return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")

    header = b64url(json.dumps({"alg": "HS256"}).encode("utf-8"))
    payload = b64url(json.dumps(email).encode("utf-8"))
    signing_input = f"{header}.{payload}".encode("ascii")
    signature = b64url(hmac.new(secret.encode("utf-8"), signing_input, hashlib.sha256).digest())
    return f"{header}.{payload}.{signature}"


def _assert_rate_limited(response) -> int:
    assert response.status_code == 429
    assert response.json() == {"detail": "Too Many Requests"}
    retry_after = int(response.headers["Retry-After"])
    assert retry_after >= 1
    return retry_after


def _register_user(client: TestClient, email: str, ip: str = "198.51.100.1") -> str:
    res = client.post(
        "/users",
        json={"user": {"name": "Tester", "email": email, "password": "password123"}},
        headers={"X-Forwarded-For": ip},
    )
    assert res.status_code == 201
    return res.json()["token"]


@pytest.mark.parametrize("login_path", ["/auth/login", "/auth/login/"])
def test_login_rate_limit_returns_429_with_retry_after(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    login_path: str,
) -> None:
    monkeypatch.setattr(settings, "RATE_LIMIT_LOGIN_MAX_REQUESTS", 3)
    monkeypatch.setattr(settings, "RATE_LIMIT_WINDOW_SECONDS", 60)

    for _ in range(3):
        res = client.post(login_path, json={})
        assert res.status_code == 401

    blocked = client.post(login_path, json={})
    _assert_rate_limited(blocked)


@pytest.mark.parametrize("signup_path", ["/users", "/users/"])
def test_signup_rate_limit_returns_429_with_retry_after(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    signup_path: str,
) -> None:
    monkeypatch.setattr(settings, "RATE_LIMIT_SIGNUP_MAX_REQUESTS", 2)
    monkeypatch.setattr(settings, "RATE_LIMIT_WINDOW_SECONDS", 60)

    for i in range(2):
        res = client.post(
            signup_path,
            json={"user": {"name": f"User {i}", "email": f"u{i}@finrott.com", "password": "password123"}},
        )
        assert res.status_code == 201

    blocked = client.post(
        signup_path,
        json={"user": {"name": "Blocked", "email": "blocked@finrott.com", "password": "password123"}},
    )
    _assert_rate_limited(blocked)


def test_differentiated_buckets_and_health_options_bypass(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "RATE_LIMIT_SIGNUP_MAX_REQUESTS", 1)
    monkeypatch.setattr(settings, "RATE_LIMIT_LOGIN_MAX_REQUESTS", 2)
    monkeypatch.setattr(settings, "RATE_LIMIT_GENERAL_MAX_REQUESTS", 1)

    first_signup = client.post(
        "/users",
        json={"user": {"name": "One", "email": "one@finrott.com", "password": "password123"}},
    )
    assert first_signup.status_code == 201
    _assert_rate_limited(
        client.post(
            "/users",
            json={"user": {"name": "Two", "email": "two@finrott.com", "password": "password123"}},
        )
    )

    # Exhausting /users must not block /auth/login, /up, or OPTIONS preflight
    login_res = client.post("/auth/login", json={})
    assert login_res.status_code == 401

    for _ in range(5):
        health_res = client.get("/up")
        assert health_res.status_code == 200
        assert health_res.json() == {"status": "ok"}

        preflight_res = client.options(
            "/auth/login",
            headers={
                "Origin": "http://localhost:3000",
                "Access-Control-Request-Method": "POST",
            },
        )
        assert preflight_res.status_code != 429
        assert preflight_res.headers.get("access-control-allow-origin") == "http://localhost:3000"


def test_x_forwarded_for_ip_isolation_and_spoof_resistance(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "RATE_LIMIT_LOGIN_MAX_REQUESTS", 2)

    # Exhaust IP A
    for _ in range(2):
        assert client.post("/auth/login", json={}, headers={"X-Forwarded-For": "203.0.113.10"}).status_code == 401
    _assert_rate_limited(client.post("/auth/login", json={}, headers={"X-Forwarded-For": "203.0.113.10"}))

    # Distinct IP B has its own clean bucket
    assert client.post("/auth/login", json={}, headers={"X-Forwarded-For": "203.0.113.11"}).status_code == 401

    # Spoofed prefix resolves to rightmost connecting IP (203.0.113.9)
    for _ in range(2):
        res = client.post(
            "/auth/login",
            json={},
            headers={"X-Forwarded-For": "1.1.1.1, 203.0.113.9"},
        )
        assert res.status_code == 401

    # Different spoofed prefix with same rightmost IP 203.0.113.9 hits exhausted bucket
    _assert_rate_limited(
        client.post(
            "/auth/login",
            json={},
            headers={"X-Forwarded-For": "8.8.8.8, 203.0.113.9"},
        )
    )
    _assert_rate_limited(
        client.post(
            "/auth/login",
            json={},
            headers={"X-Forwarded-For": "203.0.113.9"},
        )
    )

    # Empty/whitespace X-Forwarded-For entries handled cleanly without 500
    assert (
        client.post(
            "/auth/login",
            json={},
            headers={"X-Forwarded-For": " ,  , 203.0.113.12 , "},
        ).status_code
        == 401
    )
    assert client.post("/auth/login", json={}, headers={"X-Forwarded-For": " , "}).status_code == 401


def test_general_endpoint_rate_limit_keyed_per_user_and_ip(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "RATE_LIMIT_SIGNUP_MAX_REQUESTS", 10)
    monkeypatch.setattr(settings, "RATE_LIMIT_GENERAL_MAX_REQUESTS", 3)

    token_alice = _register_user(client, "alice@finrott.com", ip="198.51.100.10")
    token_bob = _register_user(client, "bob@finrott.com", ip="198.51.100.11")
    legacy_alice = _build_legacy_rails_jwt("alice@finrott.com", settings.JWT_KEY)
    shared_ip = {"X-Forwarded-For": "203.0.113.50"}

    # Alice uses raw token, Bearer token, and legacy Rails JWT — all map to user:alice@finrott.com
    assert client.get("/accounts", headers={**shared_ip, "Authorization": token_alice}).status_code == 200
    assert client.get("/accounts", headers={**shared_ip, "Authorization": f"Bearer {token_alice}"}).status_code == 200
    assert client.get("/accounts", headers={**shared_ip, "Authorization": legacy_alice}).status_code == 200

    # 4th request for Alice (even from another IP) is throttled
    _assert_rate_limited(
        client.get(
            "/accounts",
            headers={"X-Forwarded-For": "203.0.113.51", "Authorization": token_alice},
        )
    )

    # Bob from the exact same IP still has his own user bucket
    assert client.get("/accounts", headers={**shared_ip, "Authorization": token_bob}).status_code == 200

    # Unauthenticated general requests fall back to ip:<client_ip>
    for _ in range(3):
        assert client.get("/accounts", headers={"X-Forwarded-For": "203.0.113.60"}).status_code == 401
    _assert_rate_limited(client.get("/accounts", headers={"X-Forwarded-For": "203.0.113.60"}))
    assert client.get("/accounts", headers={"X-Forwarded-For": "203.0.113.61"}).status_code == 401


def test_rate_limit_disabled_allows_unlimited_requests(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "RATE_LIMIT_ENABLED", False)
    monkeypatch.setattr(settings, "RATE_LIMIT_LOGIN_MAX_REQUESTS", 1)
    monkeypatch.setattr(settings, "RATE_LIMIT_SIGNUP_MAX_REQUESTS", 1)

    for _ in range(5):
        assert client.post("/auth/login", json={}).status_code == 401


@pytest.mark.parametrize(
    ("enable_docs", "expected_status"),
    [
        (False, 404),
        (True, 200),
    ],
)
def test_enable_docs_setting_controls_openapi_endpoints(
    enable_docs: bool,
    expected_status: int,
) -> None:
    app_settings = Settings(
        JWT_KEY=settings.JWT_KEY,
        AUTO_CREATE_TABLES=False,
        ENABLE_DOCS=enable_docs,
        _env_file=None,
    )
    isolated_app = create_app(app_settings)
    with TestClient(isolated_app) as docs_client:
        for path in ("/docs", "/redoc", "/openapi.json"):
            res = docs_client.get(path)
            assert res.status_code == expected_status


def test_429_responses_include_cors_headers_for_allowed_origins(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "RATE_LIMIT_LOGIN_MAX_REQUESTS", 1)

    assert (
        client.post(
            "/auth/login",
            json={},
            headers={"Origin": "https://finrott.vercel.app"},
        ).status_code
        == 401
    )

    blocked_prod = client.post(
        "/auth/login",
        json={},
        headers={"Origin": "https://finrott.vercel.app"},
    )
    _assert_rate_limited(blocked_prod)
    assert blocked_prod.headers.get("access-control-allow-origin") == "https://finrott.vercel.app"

    blocked_local = client.post(
        "/auth/login",
        json={},
        headers={"Origin": "http://localhost:3000"},
    )
    _assert_rate_limited(blocked_local)
    assert blocked_local.headers.get("access-control-allow-origin") == "http://localhost:3000"

    blocked_evil = client.post(
        "/auth/login",
        json={},
        headers={"Origin": "https://evil.example.com"},
    )
    _assert_rate_limited(blocked_evil)
    assert "access-control-allow-origin" not in blocked_evil.headers


def test_sliding_window_expiry_reset_and_memory_sweep(session: Session) -> None:
    now = [100.0]
    store = InMemoryRateLimitStore(clock=lambda: now[0])

    # Direct store contract: consume + Retry-After ceiling + expiry + reset
    assert store.consume("k1", limit=2, window_seconds=10) == (True, 0)
    now[0] = 102.0
    assert store.consume("k1", limit=2, window_seconds=10) == (True, 0)
    now[0] = 102.2
    allowed, retry_after = store.consume("k1", limit=2, window_seconds=10)
    assert allowed is False
    assert retry_after == 8

    # At exact boundary (100.0 + 10.0 = 110.0), oldest timestamp is evicted
    now[0] = 110.0
    assert store.consume("k1", limit=2, window_seconds=10) == (True, 0)

    # reset() clears active limits immediately
    assert store.consume("k1", limit=2, window_seconds=10) == (False, 2)
    store.reset()
    assert store.consume("k1", limit=2, window_seconds=10) == (True, 0)

    # Periodic sweep handles >10,000 one-shot spoofed keys across windows cleanly
    store.reset()
    now[0] = 200.0
    for idx in range(10_500):
        ok, retry = store.consume(f"one-shot:{idx}", limit=1, window_seconds=10)
        assert ok is True
        assert retry == 0

    now[0] = 220.0
    assert store.consume("one-shot:0", limit=1, window_seconds=10) == (True, 0)

    # End-to-end HTTP sliding-window expiry via create_app + injectable clock store
    store.reset()
    now[0] = 500.0
    app_settings = Settings(
        JWT_KEY=settings.JWT_KEY,
        AUTO_CREATE_TABLES=False,
        RATE_LIMIT_LOGIN_MAX_REQUESTS=2,
        RATE_LIMIT_WINDOW_SECONDS=30,
        _env_file=None,
    )
    timed_app = create_app(app_settings, rate_limit_store=store)

    def get_session_override():
        yield session

    timed_app.dependency_overrides[get_session] = get_session_override
    with TestClient(timed_app) as timed_client:
        assert timed_client.post("/auth/login", json={}).status_code == 401
        now[0] = 505.0
        assert timed_client.post("/auth/login", json={}).status_code == 401

        blocked = timed_client.post("/auth/login", json={})
        assert _assert_rate_limited(blocked) == 25

        # Advance past first timestamp expiry (500.0 + 30.0 = 530.0)
        now[0] = 530.0
        assert timed_client.post("/auth/login", json={}).status_code == 401
    timed_app.dependency_overrides.clear()


def test_route_limits_map_method_and_path_isolation(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    token = _register_user(client, "routemap@finrott.com", ip="198.51.100.70")
    monkeypatch.setattr(settings, "RATE_LIMIT_ROUTE_LIMITS", json.dumps({"GET /accounts": 2}))

    headers = {"Authorization": token}
    assert client.get("/accounts", headers=headers).status_code == 200
    assert client.get("/accounts", headers=headers).status_code == 200
    _assert_rate_limited(client.get("/accounts", headers=headers))

    # Other routes remain unaffected under the general bucket
    assert client.get("/banks", headers=headers).status_code == 200


def test_route_limits_map_path_only_and_zero_kill_switch(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        settings,
        "RATE_LIMIT_ROUTE_LIMITS",
        json.dumps({"/banks": 0, "post /auth/login/": 0}),
    )

    _assert_rate_limited(client.get("/banks"))
    _assert_rate_limited(client.post("/auth/login", json={}))

    monkeypatch.setattr(settings, "RATE_LIMIT_ROUTE_LIMITS", "")
    monkeypatch.setattr(settings, "RATE_LIMIT_SIGNUP_MAX_REQUESTS", 0)
    _assert_rate_limited(
        client.post(
            "/users",
            json={"user": {"name": "Blocked", "email": "zero@finrott.com", "password": "password123"}},
        )
    )


def test_route_limits_map_parameterized_route_template(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    token = _register_user(client, "templatemap@finrott.com", ip="198.51.100.71")
    monkeypatch.setattr(
        settings,
        "RATE_LIMIT_ROUTE_LIMITS",
        json.dumps({"DELETE /transactions/{transaction_id}": 0}),
    )

    headers = {"Authorization": token}
    _assert_rate_limited(client.delete("/transactions/999", headers=headers))
    assert client.get("/transactions", headers=headers).status_code == 200


@pytest.mark.parametrize(
    "bad_route_limits",
    [
        "{not-valid-json",
        "[1, 2, 3]",
        json.dumps({"/banks": -1}),
        json.dumps({"/banks": True}),
        json.dumps({"banks": 5}),
        json.dumps({"123 /banks": 5}),
        json.dumps({"GET POST /banks": 5}),
    ],
)
def test_route_limits_config_validation_rejects_invalid_values(bad_route_limits: str) -> None:
    with pytest.raises(ValidationError):
        Settings(
            JWT_KEY=settings.JWT_KEY,
            AUTO_CREATE_TABLES=False,
            RATE_LIMIT_ROUTE_LIMITS=bad_route_limits,
            _env_file=None,
        )

from datetime import timedelta
import json
from pathlib import Path
import sqlite3

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
import httpx
import pytest
from sqlmodel import Session, select

from app.config import Settings, settings
from app.feature_flags import (
    FeatureFlag,
    is_feature_enabled,
    main as feature_flags_cli,
    set_feature_flag,
)
from app.main import app, create_app
from app.models import Account, PluggyItem, User, utc_now
from app.services.pluggy_client import (
    PluggyClient,
    PluggyError,
    PluggyNotConfiguredError,
    get_pluggy_client,
)
from app.services.pluggy_sync import format_synced_account_name


def register_user(client: TestClient, email: str, name: str = "Tester") -> tuple[int, str]:
    res = client.post(
        "/users",
        json={"user": {"name": name, "email": email, "password": "123456"}},
    )
    assert res.status_code == 201
    data = res.json()
    return data["id"], data["token"]


# ==========================================
# PluggyClient unit tests (httpx.MockTransport)
# ==========================================


def test_pluggy_client_caches_api_key_paginates_and_filters_bank_accounts() -> None:
    calls: list[tuple[str, str, str | None]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append((request.method, request.url.path, request.url.params.get("page")))
        if request.url.path == "/auth":
            body = json.loads(request.content.decode("utf-8"))
            assert body == {"clientId": "cid-1", "clientSecret": "sec-1"}
            return httpx.Response(200, json={"apiKey": "key-abc"})

        assert request.headers.get("X-API-KEY") == "key-abc"
        if request.url.path == "/items/item-1":
            return httpx.Response(
                200,
                json={
                    "id": "item-1",
                    "connector": {
                        "id": 212,
                        "name": "Nubank",
                        "primaryColor": "#820AD1",
                        "institutionUrl": "https://nubank.com.br",
                        "imageUrl": "https://cdn.pluggy.ai/nubank.svg",
                    },
                },
            )

        if request.url.path == "/accounts":
            page = request.url.params.get("page")
            if page == "1":
                return httpx.Response(
                    200,
                    json={
                        "page": 1,
                        "totalPages": 2,
                        "results": [
                            {"id": "acc-bank-1", "type": "BANK", "name": "Conta Corrente", "balance": 1200.5},
                            {"id": "acc-credit-1", "type": "CREDIT", "name": "Cartão", "balance": 900.0},
                        ],
                    },
                )
            return httpx.Response(
                200,
                json={
                    "page": 2,
                    "totalPages": 2,
                    "results": [
                        {"id": "acc-bank-2", "type": "BANK", "name": "Poupança", "balance": 50.0},
                    ],
                },
            )

        return httpx.Response(404, json={"message": "not found"})

    http_client = httpx.Client(transport=httpx.MockTransport(handler))
    client = PluggyClient("cid-1", "sec-1", http_client=http_client)

    item = client.get_item("item-1")
    accounts = client.list_bank_accounts("item-1")

    assert item["connector"]["name"] == "Nubank"
    assert [a["id"] for a in accounts] == ["acc-bank-1", "acc-bank-2"]
    auth_calls = [c for c in calls if c[1] == "/auth"]
    assert len(auth_calls) == 1


def test_pluggy_client_refreshes_token_on_401_and_handles_errors() -> None:
    auth_count = 0
    item_calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal auth_count, item_calls
        if request.url.path == "/auth":
            auth_count += 1
            return httpx.Response(200, json={"apiKey": f"key-{auth_count}"})

        if request.url.path == "/items/item-retry":
            item_calls += 1
            if item_calls == 1:
                return httpx.Response(401, json={"message": "expired"})
            assert request.headers.get("X-API-KEY") == "key-2"
            return httpx.Response(200, json={"id": "item-retry", "connector": {"name": "Inter"}})

        if request.url.path == "/items/item-timeout":
            raise httpx.ReadTimeout("timed out", request=request)

        return httpx.Response(500, json={"message": "boom"})

    http_client = httpx.Client(transport=httpx.MockTransport(handler))
    client = PluggyClient("cid-2", "sec-2", http_client=http_client)

    res = client.get_item("item-retry")
    assert res["connector"]["name"] == "Inter"
    assert auth_count == 2

    with pytest.raises(PluggyError, match="timed out"):
        client.get_item("item-timeout")

    with pytest.raises(PluggyError) as exc_info:
        client.get_item("item-fail")
    assert exc_info.value.status_code == 500

    empty_client = PluggyClient("", "")
    try:
        with pytest.raises(PluggyNotConfiguredError):
            empty_client.get_item("item-1")
    finally:
        empty_client.close()


def test_pluggy_client_instances_are_isolated_and_lifespan_manages_lifecycle() -> None:
    auth_calls_a = 0
    auth_calls_b = 0

    def handler_a(request: httpx.Request) -> httpx.Response:
        nonlocal auth_calls_a
        if request.url.path == "/auth":
            auth_calls_a += 1
            return httpx.Response(200, json={"apiKey": "key-a"})
        assert request.headers.get("X-API-KEY") == "key-a"
        return httpx.Response(200, json={"id": "item-1"})

    def handler_b(request: httpx.Request) -> httpx.Response:
        nonlocal auth_calls_b
        if request.url.path == "/auth":
            auth_calls_b += 1
            return httpx.Response(200, json={"apiKey": "key-b"})
        assert request.headers.get("X-API-KEY") == "key-b"
        return httpx.Response(200, json={"id": "item-1"})

    client_a = PluggyClient("same-id", "same-secret", http_client=httpx.Client(transport=httpx.MockTransport(handler_a)))
    client_b = PluggyClient("same-id", "same-secret", http_client=httpx.Client(transport=httpx.MockTransport(handler_b)))

    # Instâncias separadas não compartilham cache global de apiKey
    client_a.get_item("item-1")
    client_b.get_item("item-1")
    assert auth_calls_a == 1
    assert auth_calls_b == 1

    # Sem credenciais: lifespan deixa app.state.pluggy_client = None
    unconfigured_settings = Settings(
        _env_file=None,
        JWT_KEY="test-only-jwt-key-32-bytes-minimum-length",
        AUTO_CREATE_TABLES=False,
        PLUGGY_CLIENT_ID="",
        PLUGGY_CLIENT_SECRET="",
    )
    unconfigured_app = create_app(app_settings=unconfigured_settings)
    with TestClient(unconfigured_app):
        assert unconfigured_app.state.pluggy_client is None

    # Com credenciais: lifespan instancia no startup e fecha o pool HTTP no shutdown
    configured_settings = Settings(
        _env_file=None,
        JWT_KEY="test-only-jwt-key-32-bytes-minimum-length",
        AUTO_CREATE_TABLES=False,
        PLUGGY_CLIENT_ID="cid",
        PLUGGY_CLIENT_SECRET="secret",
    )
    configured_app = create_app(app_settings=configured_settings)
    with TestClient(configured_app):
        managed = configured_app.state.pluggy_client
        assert isinstance(managed, PluggyClient)
        assert managed._http_client.is_closed is False
    assert managed._http_client.is_closed is True
    assert configured_app.state.pluggy_client is None


def test_format_synced_account_name_handles_proxy_and_dedup() -> None:
    assert format_synced_account_name("MeuPluggy", "Conta Corrente", "Nubank Conta") == "Nubank Conta"
    assert format_synced_account_name("Nubank", "Conta Corrente", None) == "Nubank - Conta Corrente"
    assert format_synced_account_name("Nubank", "Nubank Conta", None) == "Nubank Conta"
    assert format_synced_account_name(None, None, None) == "Conta Bancária"


# ==========================================
# Feature flags & CLI tests
# ==========================================


def test_feature_flags_default_cli_and_route_guard(client: TestClient, session: Session) -> None:
    user_id, token = register_user(client, "flaguser@finrott.com")
    headers = {"Authorization": token}

    assert is_feature_enabled(session, user_id, FeatureFlag.PLUGGY_SYNC) is False
    assert is_feature_enabled(session, None, FeatureFlag.PLUGGY_SYNC) is False

    # Rotas protegidas retornam 403 enquanto a flag está desligada
    assert client.get("/accounts/connections", headers=headers).status_code == 403
    assert client.post("/accounts/sync", headers=headers).status_code == 403

    bind = session.get_bind()
    assert feature_flags_cli(["enable", "FLAGUSER@finrott.com", "pluggy_sync"], db_engine=bind) == 0
    assert is_feature_enabled(session, user_id, FeatureFlag.PLUGGY_SYNC) is True
    assert feature_flags_cli(["list", "flaguser@finrott.com"], db_engine=bind) == 0

    # Agora a rota passa pela flag (retorna lista vazia de conexões)
    conn_res = client.get("/accounts/connections", headers=headers)
    assert conn_res.status_code == 200
    assert conn_res.json() == []

    # Disable volta para 403; e-mail inexistente retorna 1
    assert feature_flags_cli(["disable", "flaguser@finrott.com", "pluggy_sync"], db_engine=bind) == 0
    assert client.get("/accounts/connections", headers=headers).status_code == 403
    assert feature_flags_cli(["enable", "missing@finrott.com", "pluggy_sync"], db_engine=bind) == 1


# ==========================================
# Transparent GET /accounts + Connections CRUD + Sync
# ==========================================


def _install_fake_pluggy(balances_by_account: dict[str, float], *, fail_mode: list[bool] | None = None) -> dict[str, int]:
    counters = {"get_item": 0, "list_bank_accounts": 0}
    should_fail = fail_mode if fail_mode is not None else [False]

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/auth":
            return httpx.Response(200, json={"apiKey": "test-api-key"})

        if should_fail[0]:
            raise httpx.ConnectError("upstream down", request=request)

        if request.url.path == "/items/item-nubank":
            counters["get_item"] += 1
            return httpx.Response(
                200,
                json={
                    "id": "item-nubank",
                    "connector": {
                        "id": 212,
                        "name": "Nubank",
                        "primaryColor": "#820AD1",
                        "institutionUrl": "https://nubank.com.br",
                        "imageUrl": "https://cdn.pluggy.ai/nubank.svg",
                    },
                },
            )

        if request.url.path == "/items/item-missing":
            return httpx.Response(404, json={"message": "Item not found"})

        if request.url.path == "/items/item-500":
            return httpx.Response(502, json={"message": "upstream"})

        if request.url.path == "/accounts":
            counters["list_bank_accounts"] += 1
            return httpx.Response(
                200,
                json={
                    "page": 1,
                    "totalPages": 1,
                    "results": [
                        {
                            "id": "pluggy-acc-checking",
                            "type": "BANK",
                            "subtype": "CHECKING_ACCOUNT",
                            "name": "Conta Corrente",
                            "balance": balances_by_account["checking"],
                        },
                        {
                            "id": "pluggy-acc-credit",
                            "type": "CREDIT",
                            "subtype": "CREDIT_CARD",
                            "name": "Cartão Nubank",
                            "balance": 999.99,
                        },
                    ],
                },
            )

        return httpx.Response(404, json={})

    fake_http = httpx.Client(transport=httpx.MockTransport(handler))
    fake_client = PluggyClient("cid", "secret", http_client=fake_http)
    app.dependency_overrides[get_pluggy_client] = lambda: fake_client
    return counters


def test_transparent_auto_sync_ttl_mirror_and_fallback(client: TestClient, session: Session) -> None:
    user_a_id, token_a = register_user(client, "alice@finrott.com")
    _, token_b = register_user(client, "bob@finrott.com")
    headers_a = {"Authorization": token_a}
    headers_b = {"Authorization": token_b}

    # Conta manual de Alice não pode ser alterada pelo sync
    manual_res = client.post(
        "/accounts",
        json={"account": {"bank_name": "Carteira Física", "balance": 150.0, "primary_color": "22050C"}},
        headers=headers_a,
    )
    assert manual_res.status_code == 201
    manual_id = manual_res.json()["id"]

    balances = {"checking": 1800.25}
    fail_mode = [False]
    counters = _install_fake_pluggy(balances, fail_mode=fail_mode)

    try:
        # Bob NÃO tem flag: GET /accounts nunca chama a Pluggy
        assert client.get("/accounts", headers=headers_b).status_code == 200
        assert counters["list_bank_accounts"] == 0

        # Habilita flag só para Alice
        set_feature_flag(session, user_a_id, FeatureFlag.PLUGGY_SYNC, True)

        # Cadastra itemId da Alice
        create_conn = client.post(
            "/accounts/connections",
            json={"pluggy_item_id": "item-nubank"},
            headers=headers_a,
        )
        assert create_conn.status_code == 201
        conn_data = create_conn.json()
        assert conn_data["connector_name"] == "Nubank"
        assert conn_data["last_sync_status"] == "ok"
        assert counters["list_bank_accounts"] == 1

        # Duplicado retorna 409
        dup_conn = client.post(
            "/accounts/connections",
            json={"connection": {"pluggy_item_id": "item-nubank"}},
            headers=headers_a,
        )
        assert dup_conn.status_code == 409

        # Item inexistente na Pluggy retorna 404; erro upstream retorna 502
        assert client.post("/accounts/connections", json={"pluggy_item_id": "item-missing"}, headers=headers_a).status_code == 404
        assert client.post("/accounts/connections", json={"pluggy_item_id": "item-500"}, headers=headers_a).status_code == 502

        # GET /accounts dentro do TTL usa cache do banco (não bate na Pluggy)
        accounts_list = client.get("/accounts", headers=headers_a).json()
        assert counters["list_bank_accounts"] == 1
        assert len(accounts_list) == 2

        synced_acc = next(a for a in accounts_list if a["pluggy_account_id"] == "pluggy-acc-checking")
        assert synced_acc["bank_name"] == "Nubank - Conta Corrente"
        assert synced_acc["balance"] == 1800.25
        assert synced_acc["primary_color"] == "820AD1"
        assert synced_acc["institution_image_url"] == "https://cdn.pluggy.ai/nubank.svg"
        # Conta CREDIT foi ignorada na Fase 1
        assert all(a["pluggy_account_id"] != "pluggy-acc-credit" for a in accounts_list)

        # Altera nome local manualmente para validar que o espelho fiel sobrescreve no próximo sync
        client.put(
            f"/accounts/{synced_acc['id']}",
            json={"account": {"bank_name": "Nome Temporário"}},
            headers=headers_a,
        )

        # Envelhece last_synced_at para além do TTL -> GET /accounts faz auto-sync transparente
        pluggy_item = session.exec(select(PluggyItem).where(PluggyItem.user_id == user_a_id)).first()
        assert pluggy_item is not None
        pluggy_item.last_synced_at = utc_now() - timedelta(seconds=settings.PLUGGY_SYNC_TTL_SECONDS + 120)
        session.add(pluggy_item)
        session.commit()

        balances["checking"] = 2345.67
        refreshed = client.get("/accounts", headers=headers_a).json()
        assert counters["list_bank_accounts"] == 2
        refreshed_synced = next(a for a in refreshed if a["pluggy_account_id"] == "pluggy-acc-checking")
        assert refreshed_synced["balance"] == 2345.67
        assert refreshed_synced["bank_name"] == "Nubank - Conta Corrente"

        manual_after = next(a for a in refreshed if a["id"] == manual_id)
        assert manual_after["balance"] == 150.0
        assert manual_after["bank_name"] == "Carteira Física"

        # POST /accounts/sync força atualização imediata mesmo dentro do TTL
        balances["checking"] = 2500.0
        sync_res = client.post("/accounts/sync", headers=headers_a)
        assert sync_res.status_code == 200
        sync_body = sync_res.json()
        assert sync_body["synced_items"] == 1
        assert sync_body["synced_accounts"] == 1
        assert sync_body["errors"] == []
        assert counters["list_bank_accounts"] == 3

        # Fallback gracioso quando a Pluggy cai e o item está stale
        pluggy_item = session.exec(select(PluggyItem).where(PluggyItem.user_id == user_a_id)).first()
        assert pluggy_item is not None
        pluggy_item.last_synced_at = utc_now() - timedelta(seconds=settings.PLUGGY_SYNC_TTL_SECONDS + 120)
        session.add(pluggy_item)
        session.commit()

        fail_mode[0] = True
        fallback_res = client.get("/accounts", headers=headers_a)
        assert fallback_res.status_code == 200
        fallback_synced = next(a for a in fallback_res.json() if a["pluggy_account_id"] == "pluggy-acc-checking")
        assert fallback_synced["balance"] == 2500.0

        conns_after_err = client.get("/accounts/connections", headers=headers_a).json()
        assert conns_after_err[0]["last_sync_status"] == "error"
        assert "upstream down" in conns_after_err[0]["last_sync_error"]

        # Bob não pode deletar conexão da Alice (anti-IDOR)
        set_feature_flag(session, session.exec(select(User).where(User.email == "bob@finrott.com")).first().id, FeatureFlag.PLUGGY_SYNC, True)
        assert client.delete(f"/accounts/connections/{conn_data['id']}", headers=headers_b).status_code == 404

        # Delete conexão sem apagar conta desvincula a conta existente
        del_conn = client.delete(f"/accounts/connections/{conn_data['id']}", headers=headers_a)
        assert del_conn.status_code == 204
        assert client.get("/accounts/connections", headers=headers_a).json() == []
        detached = next(a for a in client.get("/accounts", headers=headers_a).json() if a["id"] == synced_acc["id"])
        assert detached["pluggy_account_id"] is None
        assert detached["pluggy_item_id"] is None
    finally:
        app.dependency_overrides.pop(get_pluggy_client, None)


def test_delete_connection_with_delete_accounts_and_unconfigured_503(client: TestClient, session: Session) -> None:
    user_id, token = register_user(client, "cleanup@finrott.com")
    headers = {"Authorization": token}
    set_feature_flag(session, user_id, FeatureFlag.PLUGGY_SYNC, True)

    # Sem credenciais Pluggy no ambiente: POST /sync e POST /connections retornam 503
    app.dependency_overrides[get_pluggy_client] = lambda: None
    try:
        assert client.post("/accounts/sync", headers=headers).status_code == 503
        assert client.post("/accounts/connections", json={"pluggy_item_id": "item-nubank"}, headers=headers).status_code == 503
    finally:
        app.dependency_overrides.pop(get_pluggy_client, None)

    _install_fake_pluggy({"checking": 400.0})
    try:
        conn = client.post("/accounts/connections", json={"pluggy_item_id": "item-nubank"}, headers=headers).json()
        assert len(client.get("/accounts", headers=headers).json()) == 1

        del_res = client.delete(f"/accounts/connections/{conn['id']}?delete_accounts=true", headers=headers)
        assert del_res.status_code == 204
        assert client.get("/accounts", headers=headers).json() == []
    finally:
        app.dependency_overrides.pop(get_pluggy_client, None)


# ==========================================
# Alembic migration 0002 upgrade/downgrade test
# ==========================================


def test_alembic_migration_0002_upgrade_and_downgrade(tmp_path: Path) -> None:
    db_file = tmp_path / "pluggy_migration.db"
    conn = sqlite3.connect(db_file)
    try:
        conn.execute(
            """
            CREATE TABLE accounts (
                id INTEGER PRIMARY KEY,
                user_id INTEGER NOT NULL,
                bank_name VARCHAR,
                balance FLOAT,
                bank_id INTEGER,
                created_at DATETIME NOT NULL,
                updated_at DATETIME NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE fixed_transactions (
                id INTEGER PRIMARY KEY,
                user_id VARCHAR,
                category VARCHAR,
                description VARCHAR,
                amount FLOAT,
                date VARCHAR,
                created_at DATETIME NOT NULL,
                updated_at DATETIME NOT NULL
            )
            """
        )
        conn.execute(
            """
            INSERT INTO accounts (id, user_id, bank_name, balance, bank_id, created_at, updated_at)
            VALUES (1, 10, 'Manual', 100.0, NULL, '2026-12-01T00:00:00', '2026-12-01T00:00:00')
            """
        )
        conn.commit()
    finally:
        conn.close()

    backend_dir = Path(__file__).resolve().parent.parent
    alembic_cfg = Config(str(backend_dir / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(backend_dir / "alembic"))
    alembic_cfg.set_main_option("sqlalchemy.url", f"sqlite:///{db_file}")

    command.upgrade(alembic_cfg, "head")

    conn = sqlite3.connect(db_file)
    try:
        tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        assert {"user_feature_flags", "pluggy_items", "accounts"}.issubset(tables)

        acc_cols = {row[1] for row in conn.execute("PRAGMA table_info(accounts)").fetchall()}
        assert {"pluggy_account_id", "pluggy_item_id", "last_synced_at"}.issubset(acc_cols)
    finally:
        conn.close()

    command.downgrade(alembic_cfg, "0001_fixed_tx_validity")

    conn = sqlite3.connect(db_file)
    try:
        tables_down = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        assert "user_feature_flags" not in tables_down
        assert "pluggy_items" not in tables_down

        acc_cols_down = {row[1] for row in conn.execute("PRAGMA table_info(accounts)").fetchall()}
        assert "pluggy_account_id" not in acc_cols_down
        assert "pluggy_item_id" not in acc_cols_down
        assert "last_synced_at" not in acc_cols_down
    finally:
        conn.close()

    command.upgrade(alembic_cfg, "head")

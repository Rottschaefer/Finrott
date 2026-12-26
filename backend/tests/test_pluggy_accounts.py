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
from app.models import Account, CreditCard, PluggyItem, User, utc_now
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
        json={"user": {"name": name, "email": email, "password": "password123"}},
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
        # Conta CREDIT não vira linha em `accounts`, mas vem anexada em `credit_card`
        assert all(a["pluggy_account_id"] != "pluggy-acc-credit" for a in accounts_list)
        assert synced_acc["credit_card"] is not None
        assert synced_acc["credit_card"]["balance"] == 999.99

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
        assert sync_body["synced_credit_cards"] == 1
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
        assert detached["credit_card"] is None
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



# ==========================================
# Credit card sync (Issue #81) — CU & Edge Cases
# ==========================================


def test_pluggy_client_list_accounts_fetches_bank_and_credit_across_pages() -> None:
    seen_params: list[dict[str, str | None]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/auth":
            return httpx.Response(200, json={"apiKey": "key-xyz"})

        if request.url.path == "/accounts":
            seen_params.append(
                {
                    "page": request.url.params.get("page"),
                    "type": request.url.params.get("type"),
                }
            )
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
                        {"id": "acc-inv-1", "type": "INVESTMENT", "name": "CDB", "balance": 5000.0},
                    ],
                },
            )

        return httpx.Response(404, json={"message": "not found"})

    http_client = httpx.Client(transport=httpx.MockTransport(handler))
    pluggy = PluggyClient("cid-1", "sec-1", http_client=http_client)

    all_accounts = pluggy.list_accounts("item-1")
    all_ids = {a["id"] for a in all_accounts}
    assert {"acc-bank-1", "acc-credit-1", "acc-bank-2"}.issubset(all_ids)
    assert all(p["type"] is None for p in seen_params)

    seen_params.clear()
    bank_only = pluggy.list_bank_accounts("item-1")
    assert [a["id"] for a in bank_only] == ["acc-bank-1", "acc-bank-2"]
    assert all(p["type"] == "BANK" for p in seen_params)


def test_credit_card_sync_merging_and_edge_cases(client: TestClient, session: Session) -> None:
    user_id, token = register_user(client, "credit-cases@finrott.com")
    headers = {"Authorization": token}
    set_feature_flag(session, user_id, FeatureFlag.PLUGGY_SYNC, True)

    state: dict[str, object] = {
        "fail": False,
        "items": {
            "item-main": {
                "connector": {
                    "id": 212,
                    "name": "Nubank",
                    "primaryColor": "#820AD1",
                },
                "accounts": [
                    {
                        "id": "bank-1",
                        "type": "BANK",
                        "subtype": "CHECKING_ACCOUNT",
                        "name": "Conta Corrente",
                        "balance": 2450.5,
                    },
                    {
                        "id": "card-1",
                        "type": "CREDIT",
                        "subtype": "CREDIT_CARD",
                        "name": "Nubank Ultravioleta",
                        "balance": 1280.9,
                        "creditData": {
                            "creditLimit": 8000.0,
                            "availableCreditLimit": 6719.1,
                            "balanceDueDate": "2027-01-07T00:00:00.000Z",
                            "balanceCloseDate": "2026-12-31T00:00:00.000Z",
                        },
                    },
                    {
                        "id": "inv-ignored",
                        "type": "INVESTMENT",
                        "name": "Tesouro",
                        "balance": 9999.0,
                    },
                ],
            },
            "item-multi-bank": {
                "connector": {"id": 341, "name": "Itaú", "primaryColor": "#FF5E00"},
                "accounts": [
                    {
                        "id": "itau-savings",
                        "type": "BANK",
                        "subtype": "SAVINGS_ACCOUNT",
                        "name": "Poupança",
                        "balance": 500.0,
                    },
                    {
                        "id": "itau-checking",
                        "type": "BANK",
                        "subtype": "CHECKING_ACCOUNT",
                        "name": "Conta Corrente",
                        "balance": 1200.0,
                    },
                    {
                        "id": "itau-card",
                        "type": "CREDIT",
                        "subtype": "CREDIT_CARD",
                        "name": "Itaú Click",
                        "balance": 350.0,
                        "creditData": {
                            "creditLimit": 4000.0,
                            "availableCreditLimit": 3650.0,
                            "balanceDueDate": "2027-01-10T00:00:00.000Z",
                        },
                    },
                ],
            },
            "item-multi-card": {
                "connector": {"id": 77, "name": "Inter", "primaryColor": "#FF7A00"},
                "accounts": [
                    {
                        "id": "inter-checking",
                        "type": "BANK",
                        "subtype": "CHECKING_ACCOUNT",
                        "name": "Conta Digital",
                        "balance": 800.0,
                    },
                    {
                        "id": "inter-visa",
                        "type": "CREDIT",
                        "subtype": "CREDIT_CARD",
                        "name": "Visa",
                        "balance": 400.0,
                        "creditData": {
                            "creditLimit": 5000.0,
                            "availableCreditLimit": 4600.0,
                            "balanceDueDate": "2027-01-15T00:00:00.000Z",
                        },
                    },
                    {
                        "id": "inter-master",
                        "type": "CREDIT",
                        "subtype": "CREDIT_CARD",
                        "name": "Mastercard",
                        "balance": 600.5,
                        "creditData": {
                            "creditLimit": 3000.0,
                            "availableCreditLimit": 2399.5,
                            "balanceDueDate": "2027-01-07T00:00:00.000Z",
                        },
                    },
                ],
            },
            "item-edge": {
                "connector": {"id": 260, "name": "C6", "primaryColor": "#111111"},
                "accounts": [
                    {
                        "id": "c6-checking",
                        "type": "BANK",
                        "subtype": "CHECKING_ACCOUNT",
                        "name": "Conta C6",
                        "balance": 100.0,
                    },
                    {
                        "id": "c6-card-null",
                        "type": "CREDIT",
                        "subtype": "CREDIT_CARD",
                        "name": "C6 Sem Metadata",
                        "balance": 0.0,
                        "creditData": None,
                    },
                ],
            },
            "item-refund": {
                "connector": {"id": 33, "name": "Santander", "primaryColor": "#EC0000"},
                "accounts": [
                    {
                        "id": "san-checking",
                        "type": "BANK",
                        "subtype": "CHECKING_ACCOUNT",
                        "name": "Conta Santander",
                        "balance": 200.0,
                    },
                    {
                        "id": "san-card-refund",
                        "type": "CREDIT",
                        "subtype": "CREDIT_CARD",
                        "name": "Cartão Estorno",
                        "balance": -50.25,
                        "creditData": None,
                    },
                ],
            },
        },
    }

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/auth":
            return httpx.Response(200, json={"apiKey": "key-cc"})
        if state["fail"]:
            raise httpx.ConnectError("pluggy down", request=request)
        items = state["items"]
        assert isinstance(items, dict)
        if request.url.path.startswith("/items/"):
            item_id = request.url.path.split("/items/", 1)[1]
            data = items.get(item_id)
            if not data:
                return httpx.Response(404, json={"message": "not found"})
            return httpx.Response(200, json={"id": item_id, "connector": data["connector"]})
        if request.url.path == "/accounts":
            item_id = request.url.params.get("itemId")
            data = items.get(item_id)
            if not data:
                return httpx.Response(404, json={"message": "not found"})
            return httpx.Response(
                200,
                json={"page": 1, "totalPages": 1, "results": data["accounts"]},
            )
        return httpx.Response(404, json={})

    fake_client = PluggyClient("cid", "secret", http_client=httpx.Client(transport=httpx.MockTransport(handler)))
    app.dependency_overrides[get_pluggy_client] = lambda: fake_client

    try:
        conn_main = client.post("/accounts/connections", json={"pluggy_item_id": "item-main"}, headers=headers)
        assert conn_main.status_code == 201
        conn_multi_bank = client.post("/accounts/connections", json={"pluggy_item_id": "item-multi-bank"}, headers=headers)
        assert conn_multi_bank.status_code == 201
        conn_multi_card = client.post("/accounts/connections", json={"pluggy_item_id": "item-multi-card"}, headers=headers)
        assert conn_multi_card.status_code == 201
        conn_edge = client.post("/accounts/connections", json={"pluggy_item_id": "item-edge"}, headers=headers)
        assert conn_edge.status_code == 201
        conn_refund = client.post("/accounts/connections", json={"pluggy_item_id": "item-refund"}, headers=headers)
        assert conn_refund.status_code == 201

        accounts = client.get("/accounts", headers=headers).json()

        # CU-01 & EB-03: 1 BANK + 1 CREDIT with timezone-safe dates
        nu = next(a for a in accounts if a["pluggy_account_id"] == "bank-1")
        assert nu["account_type"] == "bank"
        assert nu["credit_card"] == {
            "balance": 1280.9,
            "credit_limit": 8000.0,
            "available_credit_limit": 6719.1,
            "due_date": "2027-01-07",
            "close_date": "2026-12-31",
            "card_count": 1,
        }
        nu_detail = client.get(f"/accounts/{nu['id']}", headers=headers).json()
        assert nu_detail["credit_card"] == nu["credit_card"]

        # EB-01: 2 BANK + 1 CREDIT attaches only to CHECKING_ACCOUNT
        itau_savings = next(a for a in accounts if a["pluggy_account_id"] == "itau-savings")
        itau_checking = next(a for a in accounts if a["pluggy_account_id"] == "itau-checking")
        assert itau_savings["credit_card"] is None
        assert itau_checking["credit_card"] is not None
        assert itau_checking["credit_card"]["balance"] == 350.0

        # EB-02: 1 BANK + 2 CREDIT stores 2 rows and aggregates in AccountResponse
        inter_cards = session.exec(
            select(CreditCard).where(
                CreditCard.user_id == user_id,
                CreditCard.pluggy_item_id == "item-multi-card",
            )
        ).all()
        assert len(inter_cards) == 2
        inter = next(a for a in accounts if a["pluggy_account_id"] == "inter-checking")
        assert inter["credit_card"]["balance"] == 1000.5
        assert inter["credit_card"]["credit_limit"] == 8000.0
        assert inter["credit_card"]["due_date"] == "2027-01-07"
        assert inter["credit_card"]["card_count"] == 2

        # EB-04 & EB-05: null creditData, zero balance, negative refund balance
        c6 = next(a for a in accounts if a["pluggy_account_id"] == "c6-checking")
        assert c6["credit_card"] == {
            "balance": 0.0,
            "credit_limit": None,
            "available_credit_limit": None,
            "due_date": None,
            "close_date": None,
            "card_count": 1,
        }
        san = next(a for a in accounts if a["pluggy_account_id"] == "san-checking")
        assert san["credit_card"]["balance"] == -50.25

        # CU-04 (upsert) + EB-06 (removed card cleanup)
        items = state["items"]
        assert isinstance(items, dict)
        items["item-main"]["accounts"][1]["balance"] = 1500.0
        items["item-main"]["accounts"][1]["creditData"]["creditLimit"] = 9000.0
        items["item-multi-card"]["accounts"] = [
            acc for acc in items["item-multi-card"]["accounts"] if acc["id"] != "inter-visa"
        ]
        sync_res = client.post("/accounts/sync", headers=headers)
        assert sync_res.status_code == 200
        # 6 cartões iniciais (Nubank + Itaú + Inter Visa/Master + C6 + Santander) - 1 removido (Inter Visa) = 5
        assert sync_res.json()["synced_credit_cards"] == 5

        main_cards = session.exec(
            select(CreditCard).where(
                CreditCard.user_id == user_id,
                CreditCard.pluggy_item_id == "item-main",
            )
        ).all()
        assert len(main_cards) == 1
        assert main_cards[0].balance == 1500.0
        assert main_cards[0].credit_limit == 9000.0

        inter_cards_after = session.exec(
            select(CreditCard).where(
                CreditCard.user_id == user_id,
                CreditCard.pluggy_item_id == "item-multi-card",
            )
        ).all()
        assert [c.pluggy_account_id for c in inter_cards_after] == ["inter-master"]

        # CU-04 (fallback on error preserves persisted credit_card)
        pluggy_item = session.exec(
            select(PluggyItem).where(
                PluggyItem.user_id == user_id,
                PluggyItem.pluggy_item_id == "item-main",
            )
        ).first()
        assert pluggy_item is not None
        pluggy_item.last_synced_at = utc_now() - timedelta(seconds=settings.PLUGGY_SYNC_TTL_SECONDS + 120)
        session.add(pluggy_item)
        session.commit()

        state["fail"] = True
        fallback_accounts = client.get("/accounts", headers=headers).json()
        nu_fallback = next(a for a in fallback_accounts if a["pluggy_account_id"] == "bank-1")
        assert nu_fallback["credit_card"]["balance"] == 1500.0

        # CU-05: delete connection cleans credit_cards for both delete_accounts=false and true
        assert client.delete(f"/accounts/connections/{conn_main.json()['id']}", headers=headers).status_code == 204
        assert (
            session.exec(
                select(CreditCard).where(
                    CreditCard.user_id == user_id,
                    CreditCard.pluggy_item_id == "item-main",
                )
            ).all()
            == []
        )

        assert (
            client.delete(
                f"/accounts/connections/{conn_multi_bank.json()['id']}?delete_accounts=true",
                headers=headers,
            ).status_code
            == 204
        )
        assert (
            session.exec(
                select(CreditCard).where(
                    CreditCard.user_id == user_id,
                    CreditCard.pluggy_item_id == "item-multi-bank",
                )
            ).all()
            == []
        )
        assert (
            session.exec(
                select(Account).where(
                    Account.user_id == user_id,
                    Account.pluggy_item_id == "item-multi-bank",
                )
            ).all()
            == []
        )

        # Clean remaining assertions for created connections
        assert conn_multi_card.status_code == 201
        assert conn_edge.status_code == 201
        assert conn_refund.status_code == 201
    finally:
        app.dependency_overrides.pop(get_pluggy_client, None)


def test_credit_only_item_and_multi_tenant_isolation(client: TestClient, session: Session) -> None:
    user_a_id, token_a = register_user(client, "cardonly-a@finrott.com")
    user_b_id, token_b = register_user(client, "cardonly-b@finrott.com")
    headers_a = {"Authorization": token_a}
    headers_b = {"Authorization": token_b}

    set_feature_flag(session, user_a_id, FeatureFlag.PLUGGY_SYNC, True)
    set_feature_flag(session, user_b_id, FeatureFlag.PLUGGY_SYNC, True)

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/auth":
            return httpx.Response(200, json={"apiKey": "key-co"})
        if request.url.path == "/items/item-card-only":
            return httpx.Response(
                200,
                json={
                    "id": "item-card-only",
                    "connector": {
                        "id": 999,
                        "name": "XP Cartão",
                        "primaryColor": "#1E1E1E",
                        "institutionUrl": "https://xpi.com.br",
                    },
                },
            )
        if request.url.path == "/accounts":
            return httpx.Response(
                200,
                json={
                    "page": 1,
                    "totalPages": 1,
                    "results": [
                        {
                            "id": "xp-card-1",
                            "type": "CREDIT",
                            "subtype": "CREDIT_CARD",
                            "name": "XP Visa Infinite",
                            "balance": 750.0,
                            "creditData": {
                                "creditLimit": 12000.0,
                                "availableCreditLimit": 11250.0,
                                "balanceDueDate": "2027-01-12T00:00:00.000Z",
                            },
                        }
                    ],
                },
            )
        return httpx.Response(404, json={})

    fake_client = PluggyClient("cid", "secret", http_client=httpx.Client(transport=httpx.MockTransport(handler)))
    app.dependency_overrides[get_pluggy_client] = lambda: fake_client

    try:
        conn_a = client.post("/accounts/connections", json={"pluggy_item_id": "item-card-only"}, headers=headers_a)
        assert conn_a.status_code == 201

        # Zero rows in `accounts`, 1 row in `credit_cards`
        assert session.exec(select(Account).where(Account.user_id == user_a_id)).all() == []
        cards_a = session.exec(select(CreditCard).where(CreditCard.user_id == user_a_id)).all()
        assert len(cards_a) == 1

        list_a = client.get("/accounts", headers=headers_a).json()
        assert len(list_a) == 1
        card_entry = list_a[0]
        assert card_entry["id"] is None
        assert card_entry["balance"] is None
        assert card_entry["account_type"] == "credit_only"
        assert card_entry["card_key"] == "credit-item-item-card-only"
        assert card_entry["primary_color"] == "1E1E1E"
        assert card_entry["credit_card"]["balance"] == 750.0
        assert card_entry["credit_card"]["credit_limit"] == 12000.0
        assert card_entry["credit_card"]["due_date"] == "2027-01-12"

        # EB-08: User B never sees User A's credit_cards or credit_only entry
        assert client.get("/accounts", headers=headers_b).json() == []
    finally:
        app.dependency_overrides.pop(get_pluggy_client, None)


def test_alembic_migration_0003_credit_cards_upgrade_downgrade_and_idempotency(
    tmp_path: Path,
) -> None:
    db_file = tmp_path / "credit_cards_migration.db"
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
        assert "credit_cards" in tables

        cc_cols = {row[1] for row in conn.execute("PRAGMA table_info(credit_cards)").fetchall()}
        assert {
            "id",
            "user_id",
            "bank_id",
            "pluggy_account_id",
            "pluggy_item_id",
            "name",
            "balance",
            "credit_limit",
            "available_credit_limit",
            "balance_due_date",
            "balance_close_date",
            "last_synced_at",
            "created_at",
            "updated_at",
        }.issubset(cc_cols)

        cc_indexes = {row[1] for row in conn.execute("PRAGMA index_list(credit_cards)").fetchall()}
        assert {
            "ix_credit_cards_user_id",
            "ix_credit_cards_pluggy_account_id",
            "ix_credit_cards_pluggy_item_id",
        }.issubset(cc_indexes)

        acc_cols = {row[1] for row in conn.execute("PRAGMA table_info(accounts)").fetchall()}
        assert "account_subtype" in acc_cols
    finally:
        conn.close()

    # Re-running upgrade is safe/idempotent
    command.upgrade(alembic_cfg, "head")


    command.downgrade(alembic_cfg, "0002_pluggy_balance_sync")

    conn = sqlite3.connect(db_file)
    try:
        tables_down = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        assert "credit_cards" not in tables_down

        acc_cols_down = {row[1] for row in conn.execute("PRAGMA table_info(accounts)").fetchall()}
        assert "account_subtype" not in acc_cols_down

        rows_down = conn.execute("SELECT id, bank_name, balance FROM accounts").fetchall()
        assert rows_down == [(1, "Manual", 100.0)]
    finally:
        conn.close()

    command.upgrade(alembic_cfg, "head")


def test_pluggy_security_hardening_item_id_pagination_and_defensive_parsing(
    client: TestClient,
    session: Session,
) -> None:
    from app.services.pluggy_client import MAX_ACCOUNT_PAGES

    user_id, token = register_user(client, "hardening@finrott.com")
    headers = {"Authorization": token}
    set_feature_flag(session, user_id, FeatureFlag.PLUGGY_SYNC, True)

    request_count = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal request_count
        request_count += 1
        if request.url.path == "/auth":
            return httpx.Response(200, json={"apiKey": "key-safe"})
        if request.url.path == "/items/item-malformed":
            return httpx.Response(
                200,
                json={
                    "id": "item-malformed",
                    "connector": {
                        "id": 99,
                        "name": "Banco Teste",
                        "primaryColor": "820AD1; background-image: url(evil)",
                    },
                },
            )
        if request.url.path == "/accounts":
            if request.url.params.get("itemId") == "item-infinite":
                return httpx.Response(
                    200,
                    json={
                        "page": int(request.url.params.get("page") or "1"),
                        "totalPages": 999,
                        "results": [{"id": f"b-{request.url.params.get('page')}", "type": "BANK", "balance": 10.0}],
                    },
                )
            return httpx.Response(
                200,
                json={
                    "page": 1,
                    "totalPages": 1,
                    "results": [
                        {"type": "BANK", "name": "Sem ID", "balance": 50.0},
                        {"id": "bank-na", "type": "BANK", "name": "Saldo Inválido", "balance": "N/A"},
                        {"type": "CREDIT", "name": "Cartão Sem ID", "balance": 100.0},
                        {"id": "card-na", "type": "CREDIT", "name": "Cartão Inválido", "balance": "bad"},
                    ],
                },
            )
        return httpx.Response(404, json={})

    fake_client = PluggyClient("cid", "secret", http_client=httpx.Client(transport=httpx.MockTransport(handler)))
    app.dependency_overrides[get_pluggy_client] = lambda: fake_client

    try:
        # Path traversal e caracteres inválidos são bloqueados com 422 antes de chamar a Pluggy
        for bad_item_id in ("../connectors", "item/123", "item?x=1", "item with space"):
            assert (
                client.post(
                    "/accounts/connections",
                    json={"pluggy_item_id": bad_item_id},
                    headers=headers,
                ).status_code
                == 422
            )
        assert request_count == 0

        # Defesa em profundidade direto no PluggyClient
        with pytest.raises(PluggyError, match="Invalid Pluggy item_id"):
            fake_client.get_item("../connectors")
        with pytest.raises(PluggyError, match="Invalid Pluggy item_id"):
            fake_client.list_accounts("a/b")
        assert request_count == 0

        # Paginação limitada contra totalPages anômalo
        paged_accounts = fake_client.list_accounts("item-infinite")
        assert len(paged_accounts) == MAX_ACCOUNT_PAGES

        # Parser defensivo ignora registros sem ID, converte "N/A" para 0.0 e descarta cor inválida
        conn = client.post(
            "/accounts/connections",
            json={"pluggy_item_id": "item-malformed"},
            headers=headers,
        )
        assert conn.status_code == 201
        accounts = client.get("/accounts", headers=headers).json()
        assert len(accounts) == 1
        assert accounts[0]["pluggy_account_id"] == "bank-na"
        assert accounts[0]["balance"] == 0.0
        assert accounts[0]["primary_color"] is None
        assert accounts[0]["credit_card"] is not None
        assert accounts[0]["credit_card"]["balance"] == 0.0
    finally:
        app.dependency_overrides.pop(get_pluggy_client, None)


# ==========================================
# Account & Credit-Only Customization (Issue #84)
# ==========================================


def test_synced_account_customization_persists_across_sync_and_resets(
    client: TestClient,
    session: Session,
) -> None:
    user_id, token = register_user(client, "custom-sync@finrott.com")
    headers = {"Authorization": token}
    set_feature_flag(session, user_id, FeatureFlag.PLUGGY_SYNC, True)

    state = {"balance": 2450.5, "bill": 1280.9}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/auth":
            return httpx.Response(200, json={"apiKey": "key-custom"})
        if request.url.path == "/items/item-main":
            return httpx.Response(
                200,
                json={
                    "id": "item-main",
                    "connector": {"id": 212, "name": "Nubank", "primaryColor": "#820AD1"},
                },
            )
        if request.url.path == "/accounts":
            return httpx.Response(
                200,
                json={
                    "page": 1,
                    "totalPages": 1,
                    "results": [
                        {
                            "id": "nu-bank-1",
                            "type": "BANK",
                            "subtype": "CHECKING_ACCOUNT",
                            "name": "Conta Corrente",
                            "balance": state["balance"],
                        },
                        {
                            "id": "nu-card-1",
                            "type": "CREDIT",
                            "subtype": "CREDIT_CARD",
                            "name": "Cartão Nubank",
                            "balance": state["bill"],
                            "creditData": {
                                "creditLimit": 8000.0,
                                "balanceDueDate": "2027-01-07T00:00:00.000Z",
                            },
                        },
                    ],
                },
            )
        return httpx.Response(404, json={})

    fake_client = PluggyClient("cid", "secret", http_client=httpx.Client(transport=httpx.MockTransport(handler)))
    app.dependency_overrides[get_pluggy_client] = lambda: fake_client

    try:
        conn = client.post("/accounts/connections", json={"pluggy_item_id": "item-main"}, headers=headers)
        assert conn.status_code == 201

        accounts = client.get("/accounts", headers=headers).json()
        assert len(accounts) == 1
        nu = accounts[0]
        assert nu["is_synced"] is True
        assert nu["default_bank_name"] == "Nubank - Conta Corrente"
        assert nu["default_primary_color"] == "820AD1"

        # Personaliza nome e cor sem alterar saldo
        upd = client.put(
            f"/accounts/{nu['id']}",
            json={"account": {"custom_name": "Meu Roxinho", "custom_primary_color": "#F4F4F5"}},
            headers=headers,
        )
        assert upd.status_code == 200
        upd_body = upd.json()
        assert upd_body["bank_name"] == "Meu Roxinho"
        assert upd_body["primary_color"] == "F4F4F5"
        assert upd_body["custom_name"] == "Meu Roxinho"
        assert upd_body["custom_primary_color"] == "F4F4F5"
        assert upd_body["default_bank_name"] == "Nubank - Conta Corrente"
        assert upd_body["default_primary_color"] == "820AD1"
        assert upd_body["credit_card"]["balance"] == 1280.9

        # Novo sync atualiza saldo e fatura, preservando overrides personalizados
        state["balance"] = 3100.0
        state["bill"] = 1500.0
        sync_res = client.post("/accounts/sync", headers=headers)
        assert sync_res.status_code == 200
        synced_nu = sync_res.json()["accounts"][0]
        assert synced_nu["balance"] == 3100.0
        assert synced_nu["credit_card"]["balance"] == 1500.0
        assert synced_nu["bank_name"] == "Meu Roxinho"
        assert synced_nu["primary_color"] == "F4F4F5"

        # Reset restaura nome e cor originais da Pluggy
        reset_res = client.put(
            f"/accounts/{nu['id']}",
            json={"account": {"reset_customization": True}},
            headers=headers,
        )
        assert reset_res.status_code == 200
        reset_body = reset_res.json()
        assert reset_body["bank_name"] == "Nubank - Conta Corrente"
        assert reset_body["primary_color"] == "820AD1"
        assert reset_body["custom_name"] is None
        assert reset_body["custom_primary_color"] is None

        # Excluir conta sincronizada remove também CreditCards e PluggyItem (sem ressurreição)
        del_res = client.delete(f"/accounts/{nu['id']}", headers=headers)
        assert del_res.status_code == 204
        assert client.get("/accounts", headers=headers).json() == []
        assert session.exec(select(CreditCard).where(CreditCard.user_id == user_id)).all() == []
        assert session.exec(select(PluggyItem).where(PluggyItem.user_id == user_id)).all() == []
    finally:
        app.dependency_overrides.pop(get_pluggy_client, None)


def test_credit_only_customization_reset_delete_and_security(
    client: TestClient,
    session: Session,
) -> None:
    user_a_id, token_a = register_user(client, "co-custom-a@finrott.com")
    user_b_id, token_b = register_user(client, "co-custom-b@finrott.com")
    headers_a = {"Authorization": token_a}
    headers_b = {"Authorization": token_b}
    set_feature_flag(session, user_a_id, FeatureFlag.PLUGGY_SYNC, True)
    set_feature_flag(session, user_b_id, FeatureFlag.PLUGGY_SYNC, True)

    state = {"bill": 750.0}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/auth":
            return httpx.Response(200, json={"apiKey": "key-coc"})
        if request.url.path == "/items/item-card-only":
            return httpx.Response(
                200,
                json={
                    "id": "item-card-only",
                    "connector": {"id": 999, "name": "XP Cartão", "primaryColor": "#1E1E1E"},
                },
            )
        if request.url.path == "/accounts":
            return httpx.Response(
                200,
                json={
                    "page": 1,
                    "totalPages": 1,
                    "results": [
                        {
                            "id": "xp-card-1",
                            "type": "CREDIT",
                            "subtype": "CREDIT_CARD",
                            "name": "XP Visa Infinite",
                            "balance": state["bill"],
                            "creditData": {"creditLimit": 12000.0},
                        }
                    ],
                },
            )
        return httpx.Response(404, json={})

    fake_client = PluggyClient("cid", "secret", http_client=httpx.Client(transport=httpx.MockTransport(handler)))
    app.dependency_overrides[get_pluggy_client] = lambda: fake_client

    try:
        assert (
            client.post("/accounts/connections", json={"pluggy_item_id": "item-card-only"}, headers=headers_a).status_code
            == 201
        )

        # Validação de ID e cor
        assert (
            client.put(
                "/accounts/credit-items/bad!id",
                json={"custom_name": "X"},
                headers=headers_a,
            ).status_code
            == 422
        )
        assert client.delete("/accounts/credit-items/bad!id", headers=headers_a).status_code == 422
        assert (
            client.put(
                "/accounts/credit-items/item-card-only",
                json={"custom_primary_color": "FFF; color: red"},
                headers=headers_a,
            ).status_code
            == 422
        )

        # Anti-IDOR: usuário B não edita nem exclui credit-item de A
        assert (
            client.put(
                "/accounts/credit-items/item-card-only",
                json={"custom_name": "Hack"},
                headers=headers_b,
            ).status_code
            == 404
        )
        assert client.delete("/accounts/credit-items/item-card-only", headers=headers_b).status_code == 404

        # Personalização válida
        upd = client.put(
            "/accounts/credit-items/item-card-only",
            json={"custom_name": "XP Branco", "custom_primary_color": "#F4F4F5"},
            headers=headers_a,
        )
        assert upd.status_code == 200
        body = upd.json()
        assert body["account_type"] == "credit_only"
        assert body["bank_name"] == "XP Branco"
        assert body["primary_color"] == "F4F4F5"
        assert body["balance"] is None
        assert body["is_synced"] is True

        # Re-sync preserva personalização e atualiza fatura
        state["bill"] = 920.0
        sync_res = client.post("/accounts/sync", headers=headers_a)
        assert sync_res.status_code == 200
        synced_card = sync_res.json()["accounts"][0]
        assert synced_card["bank_name"] == "XP Branco"
        assert synced_card["primary_color"] == "F4F4F5"
        assert synced_card["credit_card"]["balance"] == 920.0

        # Reset restaura padrão da Pluggy
        reset = client.put(
            "/accounts/credit-items/item-card-only",
            json={"reset_customization": True},
            headers=headers_a,
        )
        assert reset.status_code == 200
        assert reset.json()["primary_color"] == "1E1E1E"
        assert reset.json()["custom_name"] is None
        assert reset.json()["custom_primary_color"] is None

        # Delete remove CreditCards + PluggyItem
        assert client.delete("/accounts/credit-items/item-card-only", headers=headers_a).status_code == 204
        assert client.get("/accounts", headers=headers_a).json() == []
        assert session.exec(select(CreditCard).where(CreditCard.user_id == user_a_id)).all() == []
        assert session.exec(select(PluggyItem).where(PluggyItem.user_id == user_a_id)).all() == []
    finally:
        app.dependency_overrides.pop(get_pluggy_client, None)


def test_alembic_migration_0004_account_customization_upgrade_downgrade(tmp_path: Path) -> None:
    db_file = tmp_path / "customization_migration.db"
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
        acc_cols = {row[1] for row in conn.execute("PRAGMA table_info(accounts)").fetchall()}
        cc_cols = {row[1] for row in conn.execute("PRAGMA table_info(credit_cards)").fetchall()}
        assert {"custom_name", "custom_primary_color"}.issubset(acc_cols)
        assert {"custom_name", "custom_primary_color"}.issubset(cc_cols)
    finally:
        conn.close()

    # Idempotente
    command.upgrade(alembic_cfg, "head")

    command.downgrade(alembic_cfg, "0003_credit_cards")
    conn = sqlite3.connect(db_file)
    try:
        acc_cols_down = {row[1] for row in conn.execute("PRAGMA table_info(accounts)").fetchall()}
        cc_cols_down = {row[1] for row in conn.execute("PRAGMA table_info(credit_cards)").fetchall()}
        assert "custom_name" not in acc_cols_down
        assert "custom_primary_color" not in acc_cols_down
        assert "custom_name" not in cc_cols_down
        assert "custom_primary_color" not in cc_cols_down
        rows_down = conn.execute("SELECT id, bank_name, balance FROM accounts").fetchall()
        assert rows_down == [(1, "Manual", 100.0)]
    finally:
        conn.close()

    command.upgrade(alembic_cfg, "head")

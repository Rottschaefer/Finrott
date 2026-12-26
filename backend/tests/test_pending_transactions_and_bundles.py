from datetime import date as DateType, datetime, timedelta
from decimal import Decimal
import json
from pathlib import Path

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
import httpx
import pytest
from sqlalchemy import inspect as sa_inspect
from sqlmodel import Session, select

from app.config import Settings
from app.feature_flags import FeatureFlag, set_feature_flag
from app.main import create_app
from app.models import Account, CreditCard, PluggyItem, PluggyTransaction, Transaction, TransactionItem, utc_now
from app.services.pluggy_client import MAX_TRANSACTION_PAGES, PluggyClient, PluggyError
from app.services.pluggy_sync import sync_pluggy_item_transactions


def _register_user(client: TestClient, email: str) -> tuple[int, str]:
    res = client.post(
        "/users",
        json={"user": {"name": "Tester", "email": email, "password": "password123"}},
    )
    assert res.status_code == 201
    data = res.json()
    return data["id"], data["token"]


def _enable_pluggy_sync(session: Session, user_id: int) -> None:
    set_feature_flag(session, user_id, FeatureFlag.PLUGGY_SYNC, enabled=True)


def _seed_pluggy_item_and_accounts(
    session: Session,
    user_id: int,
    *,
    item_id: str = "item-1",
    bank_acc_id: str = "acc-bank-1",
    card_acc_id: str = "acc-card-1",
    last_tx_synced_at: datetime | None = None,
) -> PluggyItem:
    item = PluggyItem(
        user_id=user_id,
        pluggy_item_id=item_id,
        connector_name="Nubank",
        last_transactions_synced_at=last_tx_synced_at,
    )
    session.add(item)
    session.add(
        Account(
            user_id=user_id,
            bank_name="Nubank Conta",
            balance=1500.0,
            pluggy_account_id=bank_acc_id,
            pluggy_item_id=item_id,
            account_subtype="CHECKING_ACCOUNT",
        )
    )
    session.add(
        CreditCard(
            user_id=user_id,
            name="Nubank Crédito",
            balance=400.0,
            pluggy_account_id=card_acc_id,
            pluggy_item_id=item_id,
        )
    )
    session.commit()
    session.refresh(item)
    return item


class _FakePluggyClient:
    def __init__(
        self,
        by_account: dict[str, list[dict]] | None = None,
        *,
        error: PluggyError | None = None,
    ) -> None:
        self.by_account = by_account or {}
        self.error = error
        self.calls: list[dict] = []

    def list_transactions(
        self,
        account_id: str,
        *,
        created_at_from: str | None = None,
        date_from: str | None = None,
    ) -> list[dict]:
        self.calls.append(
            {
                "account_id": account_id,
                "created_at_from": created_at_from,
                "date_from": date_from,
            }
        )
        if self.error is not None:
            raise self.error
        return list(self.by_account.get(account_id, []))


def _make_mock_http_client(handler) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler))


# ==========================================
# PluggyClient.list_transactions tests
# ==========================================


def test_pluggy_client_list_transactions_cursor_pagination_and_validation() -> None:
    seen_params: list[dict[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/auth":
            return httpx.Response(200, json={"apiKey": "key-123"})
        if request.url.path == "/v2/transactions":
            params = dict(request.url.params)
            seen_params.append(params)
            after = params.get("after")
            if after is None:
                return httpx.Response(
                    200,
                    json={
                        "results": [{"id": "t1", "amount": 10}, "bad-record"],
                        "next": "https://api.pluggy.ai/v2/transactions?accountId=acc-1&after=cursor-2",
                    },
                )
            if after == "cursor-2":
                return httpx.Response(
                    200,
                    json={
                        "results": [{"id": "t2", "amount": 20}],
                        "next": "cursor-3",
                    },
                )
            return httpx.Response(200, json={"results": [{"id": "t3", "amount": 30}], "next": None})
        return httpx.Response(404)

    http = _make_mock_http_client(handler)
    pc = PluggyClient("id", "secret", http_client=http)
    try:
        txs = pc.list_transactions("acc-1", date_from="2026-11-01")
    finally:
        http.close()

    assert [t["id"] for t in txs] == ["t1", "t2", "t3"]
    assert "pageSize" not in seen_params[0]
    assert seen_params[0]["dateFrom"] == "2026-11-01"
    assert seen_params[1]["after"] == "cursor-2"
    assert seen_params[2]["after"] == "cursor-3"

    with pytest.raises(PluggyError):
        pc.list_transactions("../evil/path")

    with pytest.raises(ValueError):
        pc.list_transactions("acc-1", created_at_from="2026-12-01T00:00:00Z", date_from="2026-12-01")


def test_pluggy_client_list_transactions_caps_pages() -> None:
    page_counter = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal page_counter
        if request.url.path == "/auth":
            return httpx.Response(200, json={"apiKey": "key-123"})
        page_counter += 1
        return httpx.Response(
            200,
            json={
                "results": [{"id": f"t-{page_counter}"}],
                "next": f"cursor-{page_counter}",
            },
        )

    http = _make_mock_http_client(handler)
    pc = PluggyClient("id", "secret", http_client=http)
    try:
        txs = pc.list_transactions("acc-1", created_at_from="2026-12-01T00:00:00Z")
    finally:
        http.close()

    assert page_counter == MAX_TRANSACTION_PAGES
    assert len(txs) == MAX_TRANSACTION_PAGES


# ==========================================
# sync_pluggy_item_transactions tests
# ==========================================


def test_sync_filters_outflows_timezone_future_and_preserves_review_status(
    client: TestClient,
    session: Session,
) -> None:
    user_id, _ = _register_user(client, "sync-inbox@finrott.com")
    item = _seed_pluggy_item_and_accounts(session, user_id)
    today_brt = DateType(2026, 12, 15)

    fake = _FakePluggyClient(
        {
            "acc-bank-1": [
                # Outgoing PIX -> include, normalize negative to positive
                {
                    "id": "tx-pix-out",
                    "description": "PIX enviado Joao",
                    "amount": -45.90,
                    "type": "DEBIT",
                    "operationType": "PIX",
                    "status": "POSTED",
                    "date": "2026-12-10T14:00:00Z",
                },
                # Incoming PIX -> exclude
                {
                    "id": "tx-pix-in",
                    "description": "PIX recebido",
                    "amount": 100.00,
                    "type": "CREDIT",
                    "operationType": "PIX",
                    "date": "2026-12-10T14:00:00Z",
                },
                # Missing id / bad amount -> skip defensively
                {"description": "No ID", "amount": -10, "type": "DEBIT", "date": "2026-12-10T14:00:00Z"},
                {"id": "tx-nan", "amount": "not-a-number", "type": "DEBIT", "date": "2026-12-10T14:00:00Z"},
                {"id": "tx-bool", "amount": True, "type": "DEBIT", "date": "2026-12-10T14:00:00Z"},
            ],
            "acc-card-1": [
                # Late-night UTC purchase on Dec 1st -> Nov 30th in America/Sao_Paulo!
                {
                    "id": "tx-card-tz",
                    "description": "BAR DO ZE",
                    "descriptionRaw": "PG *BAR DO ZE",
                    "amount": 80.50,
                    "type": "DEBIT",
                    "status": "PENDING",
                    "date": "2026-12-01T01:30:00Z",
                },
                # Bill payment -> exclude
                {
                    "id": "tx-bill-pay",
                    "description": "Pagamento recebido",
                    "amount": -400.00,
                    "type": "DEBIT",
                    "operationType": "PAGAMENTO_FATURA",
                    "date": "2026-12-08T12:00:00Z",
                },
                # Future installment -> exclude
                {
                    "id": "tx-future",
                    "description": "Parcela 2/3",
                    "amount": 120.00,
                    "type": "DEBIT",
                    "date": "2026-12-20T12:00:00Z",
                },
            ],
        }
    )

    count = sync_pluggy_item_transactions(session, item, fake, today_brt=today_brt)
    assert count == 2
    assert all(c["date_from"] == "2026-11-15" and c["created_at_from"] is None for c in fake.calls)

    rows = list(session.exec(select(PluggyTransaction).where(PluggyTransaction.user_id == user_id)).all())
    assert len(rows) == 2
    by_pid = {r.pluggy_transaction_id: r for r in rows}
    assert by_pid["tx-pix-out"].amount == Decimal("45.90")
    assert by_pid["tx-pix-out"].account_type == "BANK"
    assert by_pid["tx-card-tz"].date.date() == DateType(2026, 11, 30)
    assert by_pid["tx-card-tz"].pluggy_status == "PENDING"

    # Mark tx-card-tz as ignored and re-sync with PENDING -> POSTED update: must NOT reset review_status
    by_pid["tx-card-tz"].review_status = "ignored"
    session.add(by_pid["tx-card-tz"])
    session.commit()

    fake2 = _FakePluggyClient(
        {
            "acc-bank-1": [
                {
                    "id": "tx-pix-out",
                    "description": "PIX enviado Joao",
                    "amount": -45.90,
                    "type": "DEBIT",
                    "operationType": "PIX",
                    "status": "POSTED",
                    "date": "2026-12-10T14:00:00Z",
                },
            ],
            "acc-card-1": [
                {
                    "id": "tx-card-tz",
                    "description": "Bar do Zé",
                    "amount": 80.50,
                    "type": "DEBIT",
                    "status": "POSTED",
                    "date": "2026-12-01T01:30:00Z",
                },
            ],
        }
    )
    count2 = sync_pluggy_item_transactions(session, item, fake2, today_brt=today_brt)
    assert count2 == 2
    assert all(c["created_at_from"] is not None and c["date_from"] is None for c in fake2.calls)

    rows_after = list(session.exec(select(PluggyTransaction).where(PluggyTransaction.user_id == user_id)).all())
    assert len(rows_after) == 2
    card_after = next(r for r in rows_after if r.pluggy_transaction_id == "tx-card-tz")
    assert card_after.pluggy_status == "POSTED"
    assert card_after.description == "Bar do Zé"
    assert card_after.review_status == "ignored"


# ==========================================
# Feature Flag, Inbox, Bundles & Anti-IDOR
# ==========================================


def test_pending_endpoints_require_feature_flag(client: TestClient) -> None:
    _, token = _register_user(client, "no-flag@finrott.com")
    headers = {"Authorization": token}
    assert client.get("/transactions/pending/summary", headers=headers).status_code == 403
    assert client.get("/transactions/pending", headers=headers).status_code == 403
    assert client.post("/transactions/pending/sync", headers=headers).status_code == 403


def test_inbox_approve_ignore_bundle_attach_and_zero_double_counting(
    client: TestClient,
    session: Session,
) -> None:
    user_id, token = _register_user(client, "inbox-flow@finrott.com")
    other_id, other_token = _register_user(client, "other-user@finrott.com")
    _enable_pluggy_sync(session, user_id)
    _enable_pluggy_sync(session, other_id)
    headers = {"Authorization": token}
    other_headers = {"Authorization": other_token}

    now = utc_now()
    p1 = PluggyTransaction(
        user_id=user_id,
        pluggy_transaction_id="p-1",
        pluggy_item_id="item-1",
        pluggy_account_id="acc-1",
        account_type="CREDIT",
        account_name="Nubank Crédito",
        description="Restaurante",
        amount=Decimal("100.00"),
        date=datetime(2026, 12, 10, 20, 0),
        review_status="pending",
        created_at=now,
        updated_at=now,
    )
    p2 = PluggyTransaction(
        user_id=user_id,
        pluggy_transaction_id="p-2",
        pluggy_item_id="item-1",
        pluggy_account_id="acc-1",
        account_type="CREDIT",
        account_name="Nubank Crédito",
        description="Uber ida",
        amount=Decimal("20.00"),
        date=datetime(2026, 12, 12, 19, 0),
        review_status="pending",
        created_at=now,
        updated_at=now,
    )
    p3 = PluggyTransaction(
        user_id=user_id,
        pluggy_transaction_id="p-3",
        pluggy_item_id="item-1",
        pluggy_account_id="acc-1",
        account_type="BANK",
        account_name="Nubank Conta",
        description="PIX Bar",
        amount=Decimal("30.00"),
        date=datetime(2026, 12, 12, 22, 0),
        review_status="pending",
        created_at=now,
        updated_at=now,
    )
    p4 = PluggyTransaction(
        user_id=user_id,
        pluggy_transaction_id="p-4",
        pluggy_item_id="item-1",
        pluggy_account_id="acc-1",
        account_type="CREDIT",
        account_name="Nubank Crédito",
        description="Já registrado fixo",
        amount=Decimal("50.00"),
        date=datetime(2026, 12, 5, 10, 0),
        review_status="pending",
        created_at=now,
        updated_at=now,
    )
    p5 = PluggyTransaction(
        user_id=user_id,
        pluggy_transaction_id="p-5",
        pluggy_item_id="item-1",
        pluggy_account_id="acc-1",
        account_type="CREDIT",
        account_name="Nubank Crédito",
        description="Estacionamento",
        amount=Decimal("15.00"),
        date=datetime(2026, 12, 14, 15, 0),
        review_status="pending",
        created_at=now,
        updated_at=now,
    )
    other_pending = PluggyTransaction(
        user_id=other_id,
        pluggy_transaction_id="p-other",
        pluggy_item_id="item-x",
        pluggy_account_id="acc-x",
        account_type="CREDIT",
        description="Alheia",
        amount=Decimal("99.00"),
        date=datetime(2026, 12, 14, 15, 0),
        review_status="pending",
        created_at=now,
        updated_at=now,
    )
    session.add_all([p1, p2, p3, p4, p5, other_pending])
    session.commit()
    for p in (p1, p2, p3, p4, p5, other_pending):
        session.refresh(p)

    # Summary & list
    summary = client.get("/transactions/pending/summary", headers=headers)
    assert summary.status_code == 200
    assert summary.json() == {"pending_count": 5, "total_amount": 215.0}

    pending_list = client.get("/transactions/pending", headers=headers)
    assert pending_list.status_code == 200
    assert len(pending_list.json()) == 5

    # Anti-IDOR checks (foreign pending id -> 404)
    assert (
        client.post(
            f"/transactions/pending/{other_pending.id}/approve",
            json={
                "description": "Hack",
                "amount": 10,
                "date": "2026-12-10",
                "category": "Outros",
                "category_id": "outros",
            },
            headers=headers,
        ).status_code
        == 404
    )
    assert (
        client.post(
            "/transactions/pending/ignore",
            json={"pending_ids": [other_pending.id]},
            headers=headers,
        ).status_code
        == 404
    )

    # 1 -> 1 approve with edited amount (split bill: 100 -> 50)
    app_res = client.post(
        f"/transactions/pending/{p1.id}/approve",
        json={
            "description": "Restaurante (minha parte)",
            "amount": 50.0,
            "date": "2026-12-10",
            "category": "Alimentos e bebidas",
            "category_id": "11000000",
        },
        headers=headers,
    )
    assert app_res.status_code == 201
    assert app_res.json()["amount"] == 50.0
    assert app_res.json()["items_count"] == 1

    # Conflict if approving again
    assert (
        client.post(
            f"/transactions/pending/{p1.id}/approve",
            json={
                "description": "Again",
                "amount": 50.0,
                "date": "2026-12-10",
                "category": "Alimentos e bebidas",
                "category_id": "11000000",
            },
            headers=headers,
        ).status_code
        == 409
    )

    # Ignore batch
    ign_res = client.post(
        "/transactions/pending/ignore",
        json={"pending_ids": [p4.id]},
        headers=headers,
    )
    assert ign_res.status_code == 200
    assert ign_res.json() == {"ignored_count": 1}

    # N -> 1 bundle mixing Pluggy items + manual off-bank item
    bundle_res = client.post(
        "/transactions/pending/bundle",
        json={
            "pending_ids": [p2.id, p3.id],
            "description": "Saída Sexta",
            "category": "Lazer",
            "category_id": "lazer",
            "date": "2026-12-12",
            "manual_items": [{"description": "Couvert em dinheiro", "amount": 10.0}],
        },
        headers=headers,
    )
    assert bundle_res.status_code == 201
    bundle = bundle_res.json()
    assert bundle["amount"] == 60.0  # 20 + 30 + 10
    assert bundle["items_count"] == 3
    sources = sorted(i["source"] for i in bundle["items"])
    assert sources == ["manual", "pluggy", "pluggy"]

    # Zero double-counting in category aggregation
    cats = client.get("/categories/transactions?month=12&year=2026", headers=headers)
    assert cats.status_code == 200
    cat_map = {c["category_id"]: c["total_amount"] for c in cats.json()["amountsPerCategory"]}
    assert cat_map["11000000"] == 50.0
    assert cat_map["lazer"] == 60.0

    # Category list exposes items_count
    lazer_txs = client.get("/categories/transactions/lazer?month=12&year=2026", headers=headers)
    assert lazer_txs.status_code == 200
    assert lazer_txs.json()["transactionsPerCategory"][0]["items_count"] == 3

    # Create standalone manual transaction and attach p5 -> preserves original as seed item #1
    manual_tx_res = client.post(
        "/transactions",
        json={
            "transactions": [
                {
                    "description": "Shopping",
                    "amount": 100.0,
                    "category": "Compras",
                    "category_id": "compras",
                    "date": "2026-12-14",
                }
            ]
        },
        headers=headers,
    )
    assert manual_tx_res.status_code == 201
    manual_tx_id = manual_tx_res.json()["id"]

    # Anti-IDOR on attach
    assert (
        client.post(
            "/transactions/pending/attach",
            json={"pending_ids": [p5.id], "target_transaction_id": manual_tx_id},
            headers=other_headers,
        ).status_code
        == 404
    )

    attach_res = client.post(
        "/transactions/pending/attach",
        json={"pending_ids": [p5.id], "target_transaction_id": manual_tx_id},
        headers=headers,
    )
    assert attach_res.status_code == 200
    attached = attach_res.json()
    assert attached["amount"] == 115.0  # 100 (seed) + 15 (p5)
    assert attached["items_count"] == 2

    # Remove p5 item from bundle -> recalculates total & reopens p5 as pending!
    p5_item = next(i for i in attached["items"] if i["source"] == "pluggy")
    del_item_res = client.delete(
        f"/transactions/{manual_tx_id}/items/{p5_item['id']}",
        headers=headers,
    )
    assert del_item_res.status_code == 200
    assert del_item_res.json()["amount"] == 100.0
    assert del_item_res.json()["items_count"] == 1

    # Removing the sole remaining item returns 422
    last_item_id = del_item_res.json()["items"][0]["id"]
    assert (
        client.delete(
            f"/transactions/{manual_tx_id}/items/{last_item_id}",
            headers=headers,
        ).status_code
        == 422
    )

    # p5 is back in pending inbox!
    summary_after = client.get("/transactions/pending/summary", headers=headers)
    assert summary_after.json()["pending_count"] == 1

    # Deleting parent bundle cascades transaction_items and marks linked pluggy_tx as ignored
    del_bundle = client.delete(f"/transactions/{bundle['id']}", headers=headers)
    assert del_bundle.status_code == 204
    p2_reloaded = session.get(PluggyTransaction, p2.id)
    assert p2_reloaded is not None
    assert p2_reloaded.review_status == "ignored"
    assert p2_reloaded.imported_transaction_id is None


def test_manual_bundle_items_work_without_pluggy_flag(client: TestClient) -> None:
    _, token = _register_user(client, "manual-bundle@finrott.com")
    headers = {"Authorization": token}

    tx_res = client.post(
        "/transactions",
        json={
            "transactions": [
                {
                    "description": "Cinema",
                    "amount": 40.0,
                    "category": "Lazer",
                    "category_id": "lazer",
                    "date": "2026-12-10",
                }
            ]
        },
        headers=headers,
    )
    tx_id = tx_res.json()["id"]

    add_res = client.post(
        f"/transactions/{tx_id}/items",
        json={"description": "Pipoca", "amount": 25.50},
        headers=headers,
    )
    assert add_res.status_code == 201
    data = add_res.json()
    assert data["amount"] == 65.5
    assert data["items_count"] == 2

    items_res = client.get(f"/transactions/{tx_id}/items", headers=headers)
    assert items_res.status_code == 200
    assert len(items_res.json()) == 2

    # GET /transactions supports month/year filtering
    filtered = client.get("/transactions?month=12&year=2026", headers=headers)
    assert filtered.status_code == 200
    assert filtered.json()[0]["items_count"] == 2
    assert client.get("/transactions?month=11&year=2026", headers=headers).json() == []


def test_pending_sync_endpoint_handles_configured_and_errors(
    client: TestClient,
    session: Session,
) -> None:
    app = client.app
    user_id, token = _register_user(client, "force-sync@finrott.com")
    _enable_pluggy_sync(session, user_id)
    headers = {"Authorization": token}

    # Unconfigured pluggy_client -> 503
    app.state.pluggy_client = None
    assert client.post("/transactions/pending/sync", headers=headers).status_code == 503

    _seed_pluggy_item_and_accounts(session, user_id)
    app.state.pluggy_client = _FakePluggyClient(
        {
            "acc-bank-1": [
                {
                    "id": "tx-live-1",
                    "description": "Padaria",
                    "amount": -18.0,
                    "type": "DEBIT",
                    "date": datetime.now().date().isoformat() + "T10:00:00Z",
                }
            ]
        }
    )
    res = client.post("/transactions/pending/sync", headers=headers)
    assert res.status_code == 200
    assert res.json()["synced_items"] == 1
    assert res.json()["synced_transactions"] == 1
    assert res.json()["pending_count"] == 1

    # Graceful error recording on PluggyError
    app.state.pluggy_client = _FakePluggyClient(error=PluggyError("Upstream down"))
    res_err = client.post("/transactions/pending/sync", headers=headers)
    assert res_err.status_code == 200
    assert len(res_err.json()["errors"]) == 1


# ==========================================
# Alembic Migration 0006 idempotency test
# ==========================================


def test_migration_0006_upgrade_idempotent_and_downgrade(tmp_path: Path) -> None:
    db_file = tmp_path / "mig0006.db"
    db_url = f"sqlite:///{db_file}"

    backend_dir = Path(__file__).resolve().parent.parent
    cfg = Config(str(backend_dir / "alembic.ini"))
    cfg.set_main_option("script_location", str(backend_dir / "alembic"))
    cfg.set_main_option("sqlalchemy.url", db_url)

    command.upgrade(cfg, "head")
    # Re-run upgrade to verify idempotency
    command.upgrade(cfg, "head")

    from sqlalchemy import create_engine

    engine = create_engine(db_url)
    try:
        insp = sa_inspect(engine)
        tables = set(insp.get_table_names())
        assert "pluggy_transactions" in tables
        assert "transaction_items" in tables
        if "pluggy_items" in tables:
            cols = {c["name"] for c in insp.get_columns("pluggy_items")}
            assert "last_transactions_synced_at" in cols

        command.downgrade(cfg, "0005_user_id_and_fks")
        insp_after = sa_inspect(engine)
        tables_after = set(insp_after.get_table_names())
        assert "pluggy_transactions" not in tables_after
        assert "transaction_items" not in tables_after

        # Re-upgrade back to head
        command.upgrade(cfg, "head")
        assert "pluggy_transactions" in set(sa_inspect(engine).get_table_names())
    finally:
        engine.dispose()

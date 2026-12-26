from pathlib import Path
import sqlite3

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
import pytest
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from app.models import (
    Account,
    Bank,
    CreditCard,
    FixedTransaction,
    PluggyItem,
    Transaction,
    User,
    UserFeatureFlag,
)

EXPECTED_FKS = {
    ("accounts", "user_id", "users", "id", "CASCADE"),
    ("accounts", "bank_id", "banks", "id", "SET NULL"),
    ("credit_cards", "user_id", "users", "id", "CASCADE"),
    ("credit_cards", "bank_id", "banks", "id", "SET NULL"),
    ("user_feature_flags", "user_id", "users", "id", "CASCADE"),
    ("pluggy_items", "user_id", "users", "id", "CASCADE"),
    ("transactions", "user_id", "users", "id", "CASCADE"),
    ("fixed_transactions", "user_id", "users", "id", "CASCADE"),
}


def register_user(client: TestClient, email: str) -> tuple[int, str]:
    res = client.post(
        "/users",
        json={"user": {"name": "Tester", "email": email, "password": "password123"}},
    )
    assert res.status_code == 201
    data = res.json()
    return data["id"], data["token"]


def test_transactions_and_fixed_transactions_use_int_user_id(client: TestClient) -> None:
    user_id, token = register_user(client, "int-user@finrott.com")
    headers = {"Authorization": token}

    tx_res = client.post(
        "/transactions",
        json={
            "transactions": [
                {
                    "description": "Café",
                    "amount": 12.5,
                    "category": "Alimentação",
                    "category_id": "cat-food",
                    "date": "2026-12-10",
                }
            ]
        },
        headers=headers,
    )
    assert tx_res.status_code == 201
    assert isinstance(tx_res.json()["user_id"], int)
    assert tx_res.json()["user_id"] == user_id

    fx_res = client.post(
        "/fixed_transactions",
        json={
            "description": "Internet",
            "amount": 100.0,
            "category": "Moradia",
            "date": "2026-12-05",
        },
        headers=headers,
    )
    assert fx_res.status_code == 201
    assert isinstance(fx_res.json()["user_id"], int)
    assert fx_res.json()["user_id"] == user_id


def test_create_account_with_missing_bank_id_returns_404(client: TestClient) -> None:
    _, token = register_user(client, "missing-bank@finrott.com")
    res = client.post(
        "/accounts",
        json={"account": {"bank_name": "Fantasma", "balance": 10.0, "bank_id": 99999}},
        headers={"Authorization": token},
    )
    assert res.status_code == 404
    assert res.json()["detail"] == "Bank not found"


def test_sqlite_enforces_foreign_keys_cascade_and_set_null(
    client: TestClient,
    session: Session,
) -> None:
    user_id, token = register_user(client, "fk-check@finrott.com")
    headers = {"Authorization": token}

    # Invalid user_id / bank_id must fail at DB layer
    session.add(Account(user_id=99999, bank_name="Orphan", balance=0.0))
    with pytest.raises(IntegrityError):
        session.commit()
    session.rollback()

    session.add(Account(user_id=user_id, bank_name="BadBank", balance=0.0, bank_id=99999))
    with pytest.raises(IntegrityError):
        session.commit()
    session.rollback()

    session.add(Transaction(user_id=99999, description="Orphan tx"))
    with pytest.raises(IntegrityError):
        session.commit()
    session.rollback()

    session.add(FixedTransaction(user_id=99999, description="Orphan fixed"))
    with pytest.raises(IntegrityError):
        session.commit()
    session.rollback()

    # Create valid bank + all dependent rows
    bank = Bank(name="Banco Teste", primary_color="820AD1")
    session.add(bank)
    session.commit()
    session.refresh(bank)

    account = Account(user_id=user_id, bank_name="Conta", balance=100.0, bank_id=bank.id)
    card = CreditCard(
        user_id=user_id,
        bank_id=bank.id,
        pluggy_account_id="cc-1",
        pluggy_item_id="item-1",
        name="Cartão",
        balance=50.0,
    )
    item = PluggyItem(user_id=user_id, pluggy_item_id="item-1")
    flag = UserFeatureFlag(user_id=user_id, flag_key="pluggy_sync", enabled=True)
    tx = Transaction(user_id=user_id, description="Almoço")
    fx = FixedTransaction(user_id=user_id, description="Aluguel")
    session.add_all([account, card, item, flag, tx, fx])
    session.commit()

    # Deleting Bank sets bank_id to NULL without deleting Account or CreditCard
    del_bank = client.delete(f"/banks/{bank.id}", headers=headers)
    assert del_bank.status_code == 204
    session.expire_all()
    refreshed_acc = session.get(Account, account.id)
    refreshed_card = session.get(CreditCard, card.id)
    assert refreshed_acc is not None and refreshed_acc.bank_id is None
    assert refreshed_card is not None and refreshed_card.bank_id is None

    # Deleting User cascades across all 6 user-owned tables
    user = session.get(User, user_id)
    assert user is not None
    session.delete(user)
    session.commit()

    assert session.exec(select(Account).where(Account.user_id == user_id)).all() == []
    assert session.exec(select(CreditCard).where(CreditCard.user_id == user_id)).all() == []
    assert session.exec(select(PluggyItem).where(PluggyItem.user_id == user_id)).all() == []
    assert session.exec(select(UserFeatureFlag).where(UserFeatureFlag.user_id == user_id)).all() == []
    assert session.exec(select(Transaction).where(Transaction.user_id == user_id)).all() == []
    assert session.exec(select(FixedTransaction).where(FixedTransaction.user_id == user_id)).all() == []


def _collect_fks(conn: sqlite3.Connection, tables: set[str]) -> set[tuple[str, str, str, str, str]]:
    found: set[tuple[str, str, str, str, str]] = set()
    for table in tables:
        for row in conn.execute(f"PRAGMA foreign_key_list({table})").fetchall():
            # (id, seq, table, from, to, on_update, on_delete, match)
            found.add((table, row[3], row[2], row[4], row[6]))
    return found


def test_alembic_migration_0005_upgrade_idempotency_fk_enforcement_and_downgrade(
    tmp_path: Path,
) -> None:
    db_file = tmp_path / "prod_like_pre_0005.db"
    conn = sqlite3.connect(db_file)
    try:
        conn.executescript(
            """
            CREATE TABLE users (
                id INTEGER PRIMARY KEY,
                name VARCHAR NOT NULL,
                email VARCHAR NOT NULL UNIQUE,
                password_digest VARCHAR NOT NULL,
                created_at DATETIME NOT NULL,
                updated_at DATETIME NOT NULL
            );
            CREATE TABLE banks (
                id INTEGER PRIMARY KEY,
                name VARCHAR,
                primary_color VARCHAR,
                institution_url VARCHAR,
                institution_image_url VARCHAR,
                created_at DATETIME NOT NULL,
                updated_at DATETIME NOT NULL
            );
            CREATE TABLE accounts (
                id INTEGER PRIMARY KEY,
                user_id INTEGER NOT NULL,
                bank_name VARCHAR,
                balance FLOAT,
                bank_id INTEGER,
                created_at DATETIME NOT NULL,
                updated_at DATETIME NOT NULL
            );
            CREATE TABLE transactions (
                id INTEGER PRIMARY KEY,
                pluggy_id VARCHAR,
                description TEXT,
                currency_code VARCHAR,
                amount NUMERIC,
                date DATETIME,
                category VARCHAR,
                category_id VARCHAR,
                account_pluggy_id VARCHAR,
                status VARCHAR,
                transaction_type VARCHAR,
                merchant_business_name VARCHAR,
                merchant_category VARCHAR,
                user_id VARCHAR,
                created_at DATETIME NOT NULL,
                updated_at DATETIME NOT NULL
            );
            CREATE TABLE fixed_transactions (
                id INTEGER PRIMARY KEY,
                user_id VARCHAR,
                category VARCHAR,
                description VARCHAR,
                amount FLOAT,
                date VARCHAR,
                created_at DATETIME NOT NULL,
                updated_at DATETIME NOT NULL
            );
            CREATE TABLE ar_internal_metadata (key VARCHAR PRIMARY KEY, value VARCHAR);
            CREATE TABLE schema_migrations (version VARCHAR PRIMARY KEY);
            CREATE TABLE items (id INTEGER PRIMARY KEY, name VARCHAR);

            INSERT INTO users (id, name, email, password_digest, created_at, updated_at)
            VALUES (1, 'Eduardo', 'edu@finrott.com', 'hash', '2026-01-01T00:00:00', '2026-01-01T00:00:00');
            INSERT INTO banks (id, name, primary_color, created_at, updated_at)
            VALUES (1, 'Nubank', '820AD1', '2026-01-01T00:00:00', '2026-01-01T00:00:00');
            INSERT INTO accounts (id, user_id, bank_name, balance, bank_id, created_at, updated_at)
            VALUES (1, 1, 'Nubank', 250.0, 1, '2026-01-01T00:00:00', '2026-01-01T00:00:00');
            INSERT INTO transactions (id, description, amount, user_id, created_at, updated_at)
            VALUES (1, 'Mercado', 99.9, '1', '2026-01-02T00:00:00', '2026-01-02T00:00:00');
            INSERT INTO fixed_transactions (id, user_id, category, description, amount, date, created_at, updated_at)
            VALUES (1, '1', 'Moradia', 'Aluguel', 1500.0, '2026-01-05', '2026-01-01T00:00:00', '2026-01-01T00:00:00');
            INSERT INTO ar_internal_metadata (key, value) VALUES ('environment', 'production');
            INSERT INTO schema_migrations (version) VALUES ('20230101000000');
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
        assert "items" not in tables
        assert "schema_migrations" not in tables
        assert "ar_internal_metadata" not in tables

        for table in ("transactions", "fixed_transactions"):
            cols = {row[1]: row for row in conn.execute(f"PRAGMA table_info({table})").fetchall()}
            assert cols["user_id"][2].upper() == "INTEGER"
            assert cols["user_id"][3] == 1  # NOT NULL
            row = conn.execute(f"SELECT user_id, typeof(user_id) FROM {table} WHERE id = 1").fetchone()
            assert row == (1, "integer")

        managed_tables = {
            "accounts",
            "credit_cards",
            "user_feature_flags",
            "pluggy_items",
            "transactions",
            "fixed_transactions",
        }
        assert EXPECTED_FKS.issubset(_collect_fks(conn, managed_tables))
    finally:
        conn.close()

    # Re-running upgrade is idempotent
    command.upgrade(alembic_cfg, "head")

    # Downgrade to 0004 removes FKs and reverts user_id back to nullable VARCHAR keeping data
    command.downgrade(alembic_cfg, "0004_account_customization")
    conn = sqlite3.connect(db_file)
    try:
        managed_tables = {
            "accounts",
            "credit_cards",
            "user_feature_flags",
            "pluggy_items",
            "transactions",
            "fixed_transactions",
        }
        assert _collect_fks(conn, managed_tables) == set()
        for table in ("transactions", "fixed_transactions"):
            cols = {row[1]: row for row in conn.execute(f"PRAGMA table_info({table})").fetchall()}
            assert cols["user_id"][2].upper() == "VARCHAR"
            assert cols["user_id"][3] == 0  # nullable
            assert conn.execute(f"SELECT id, description FROM {table}").fetchone()[0] == 1
    finally:
        conn.close()

    # Upgrade back to head and verify live SQLite FK enforcement
    command.upgrade(alembic_cfg, "head")
    conn = sqlite3.connect(db_file)
    try:
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute(
            """
            INSERT INTO credit_cards (id, user_id, bank_id, pluggy_account_id, pluggy_item_id, name, balance, created_at, updated_at)
            VALUES (1, 1, 1, 'cc-1', 'item-1', 'Card', 50.0, '2026-01-01T00:00:00', '2026-01-01T00:00:00')
            """
        )
        conn.execute(
            """
            INSERT INTO pluggy_items (id, user_id, pluggy_item_id, created_at, updated_at)
            VALUES (1, 1, 'item-1', '2026-01-01T00:00:00', '2026-01-01T00:00:00')
            """
        )
        conn.execute(
            """
            INSERT INTO user_feature_flags (user_id, flag_key, enabled, created_at, updated_at)
            VALUES (1, 'pluggy_sync', 1, '2026-01-01T00:00:00', '2026-01-01T00:00:00')
            """
        )
        conn.commit()

        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                """
                INSERT INTO transactions (id, description, amount, user_id, created_at, updated_at)
                VALUES (2, 'Invalid', 10.0, 999, '2026-01-02T00:00:00', '2026-01-02T00:00:00')
                """
            )

        conn.execute("DELETE FROM banks WHERE id = 1")
        assert conn.execute("SELECT bank_id FROM accounts WHERE id = 1").fetchone() == (None,)
        assert conn.execute("SELECT bank_id FROM credit_cards WHERE id = 1").fetchone() == (None,)

        conn.execute("DELETE FROM users WHERE id = 1")
        for table in (
            "accounts",
            "credit_cards",
            "pluggy_items",
            "user_feature_flags",
            "transactions",
            "fixed_transactions",
        ):
            assert conn.execute(f"SELECT count(*) FROM {table}").fetchone() == (0,)
    finally:
        conn.close()

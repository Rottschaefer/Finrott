from pathlib import Path
import sqlite3

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient


def register_user(client: TestClient, email: str) -> str:
    res = client.post(
        "/users",
        json={"user": {"name": "User", "email": email, "password": "password123"}},
    )
    return res.json()["token"]


def test_alembic_migration_adds_columns_backfills_legacy_rows_and_downgrades(
    tmp_path: Path,
) -> None:
    db_file = tmp_path / "legacy.db"
    conn = sqlite3.connect(db_file)
    try:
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
            INSERT INTO fixed_transactions
                (id, user_id, category, description, amount, date, created_at, updated_at)
            VALUES
                (1, '10', 'Moradia', 'Aluguel', 1500.0, '2026-08-15', '2026-08-15T10:00:00', '2026-08-15T10:00:00'),
                (2, '10', 'Assinaturas', 'Streaming', 55.0, '2026-09', '2026-09-01T10:00:00', '2026-09-01T10:00:00'),
                (3, '10', 'Saúde', 'Plano', 300.0, NULL, '2025-11-10T12:30:00', '2025-11-10T12:30:00')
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
        cols = {
            row[1]
            for row in conn.execute("PRAGMA table_info(fixed_transactions)").fetchall()
        }
        assert {"series_id", "effective_from", "effective_until"}.issubset(cols)

        indexes = {
            row[1]
            for row in conn.execute("PRAGMA index_list(fixed_transactions)").fetchall()
        }
        assert {
            "ix_fixed_transactions_series_id",
            "ix_fixed_transactions_effective_from",
            "ix_fixed_transactions_effective_until",
        }.issubset(indexes)

        rows = conn.execute(
            "SELECT id, series_id, effective_from, effective_until FROM fixed_transactions ORDER BY id"
        ).fetchall()
        assert rows == [
            (1, "legacy-1", "2026-08-01", None),
            (2, "legacy-2", "2026-09-01", None),
            (3, "legacy-3", "2025-11-01", None),
        ]
    finally:
        conn.close()

    # Downgrade and re-upgrade cleanly
    command.downgrade(alembic_cfg, "base")
    conn = sqlite3.connect(db_file)
    try:
        cols_after_down = {
            row[1]
            for row in conn.execute("PRAGMA table_info(fixed_transactions)").fetchall()
        }
        assert "series_id" not in cols_after_down
        assert "effective_from" not in cols_after_down
        assert "effective_until" not in cols_after_down
    finally:
        conn.close()

    command.upgrade(alembic_cfg, "head")


def test_fixed_transaction_month_bounds_and_validation(client: TestClient) -> None:
    token = register_user(client, "validity@finrott.com")
    headers = {"Authorization": token}

    # Fixed expense starting in Dec 2026 (no end)
    res = client.post(
        "/fixed_transactions/",
        json={
            "description": "Academia",
            "amount": 120.0,
            "category": "Saúde",
            "date": "2026-12-05",
        },
        headers=headers,
    )
    assert res.status_code == 201
    created = res.json()
    assert created["effective_from"] == "2026-12-01"
    assert created["effective_until"] is None
    assert created["series_id"]

    # Bounded fixed expense (Dec 2026 to Feb 2027)
    bounded = client.post(
        "/fixed_transactions",
        json={
            "description": "Curso",
            "amount": 200.0,
            "category": "Educação",
            "date": "2026-12-01",
            "effective_from": "2026-12",
            "effective_until": "2027-02",
        },
        headers=headers,
    )
    assert bounded.status_code == 201
    assert bounded.json()["effective_until"] == "2027-02-01"

    # Reject effective_until < effective_from and malformed query params
    bad_range = client.post(
        "/fixed_transactions",
        json={
            "description": "Inválido",
            "amount": 50.0,
            "category": "Outros",
            "date": "2026-12-01",
            "effective_from": "2026-12",
            "effective_until": "2026-11",
        },
        headers=headers,
    )
    assert bad_range.status_code == 422

    assert client.get("/categories/fixed_transactions?month=12", headers=headers).status_code == 422
    assert (
        client.get("/categories/fixed_transactions?month=13&year=2026", headers=headers).status_code
        == 422
    )

    # Prior month (Nov 2026): zero
    assert client.get("/fixed_transactions?month=11&year=2026", headers=headers).json() == []
    assert client.get("/categories/fixed_transactions?month=11&year=2026", headers=headers).json() == {
        "total_amount": 0.0
    }

    # Dec 2026 & Feb 2027: both active (320.0)
    assert client.get("/categories/fixed_transactions?month=12&year=2026", headers=headers).json() == {
        "total_amount": 320.0
    }
    assert client.get("/categories/fixed_transactions?month=2&year=2027", headers=headers).json() == {
        "total_amount": 320.0
    }

    # Mar 2027: only Academia active (120.0)
    mar_list = client.get("/fixed_transactions?month=3&year=2027", headers=headers).json()
    assert [item["description"] for item in mar_list] == ["Academia"]
    assert client.get("/categories/fixed_transactions?month=3&year=2027", headers=headers).json() == {
        "total_amount": 120.0
    }


def test_update_fixed_transaction_across_all_three_scopes(client: TestClient) -> None:
    token = register_user(client, "scopes-put@finrott.com")
    headers = {"Authorization": token}

    # Rent starting in Jan 2026 at R$ 1000
    create_res = client.post(
        "/fixed_transactions",
        json={
            "description": "Aluguel",
            "amount": 1000.0,
            "category": "Moradia",
            "date": "2026-01-05",
            "effective_from": "2026-01",
        },
        headers=headers,
    )
    tx_id = create_res.json()["id"]

    # 1. Adjust from March 2026 onward to R$ 1200 ("from_this_month")
    upd_from = client.put(
        f"/fixed_transactions/{tx_id}",
        json={
            "amount": 1200.0,
            "scope": "from_this_month",
            "month": 3,
            "year": 2026,
        },
        headers=headers,
    )
    assert upd_from.status_code == 200
    mar_slice_id = upd_from.json()["id"]
    assert upd_from.json()["effective_from"] == "2026-03-01"
    assert upd_from.json()["effective_until"] is None

    # Jan & Feb stay 1000; Mar & Apr become 1200
    assert client.get("/categories/fixed_transactions?month=2&year=2026", headers=headers).json() == {
        "total_amount": 1000.0
    }
    assert client.get("/categories/fixed_transactions?month=3&year=2026", headers=headers).json() == {
        "total_amount": 1200.0
    }
    assert client.get("/categories/fixed_transactions?month=4&year=2026", headers=headers).json() == {
        "total_amount": 1200.0
    }

    # 2. Override only May 2026 ("this_month" 3-way split on [2026-03, NULL]) to R$ 1500
    upd_may = client.put(
        f"/fixed_transactions/{mar_slice_id}",
        json={
            "amount": 1500.0,
            "description": "Aluguel + Condomínio Extra",
            "scope": "this_month",
            "month": 5,
            "year": 2026,
        },
        headers=headers,
    )
    assert upd_may.status_code == 200
    may_slice_id = upd_may.json()["id"]
    assert upd_may.json()["effective_from"] == "2026-05-01"
    assert upd_may.json()["effective_until"] == "2026-05-01"

    assert client.get("/categories/fixed_transactions?month=4&year=2026", headers=headers).json() == {
        "total_amount": 1200.0
    }
    assert client.get("/categories/fixed_transactions?month=5&year=2026", headers=headers).json() == {
        "total_amount": 1500.0
    }
    assert client.get("/categories/fixed_transactions?month=6&year=2026", headers=headers).json() == {
        "total_amount": 1200.0
    }

    # Edit single-month slice in-place
    upd_may_again = client.put(
        f"/fixed_transactions/{may_slice_id}",
        json={"amount": 1550.0, "scope": "this_month", "month": 5, "year": 2026},
        headers=headers,
    )
    assert upd_may_again.status_code == 200
    assert upd_may_again.json()["id"] == may_slice_id
    assert client.get("/categories/fixed_transactions?month=5&year=2026", headers=headers).json() == {
        "total_amount": 1550.0
    }

    # 3. Update "all" occurrences across the split series and clamp effective_until to Aug 2026
    upd_all = client.put(
        f"/fixed_transactions/{may_slice_id}",
        json={
            "description": "Aluguel Unificado",
            "category": "Aluguel",
            "effective_until": "2026-08",
            "scope": "all",
        },
        headers=headers,
    )
    assert upd_all.status_code == 200

    feb_items = client.get("/fixed_transactions?month=2&year=2026", headers=headers).json()
    jun_items = client.get("/fixed_transactions?month=6&year=2026", headers=headers).json()
    sep_items = client.get("/fixed_transactions?month=9&year=2026", headers=headers).json()
    assert feb_items[0]["description"] == "Aluguel Unificado"
    assert feb_items[0]["amount"] == 1000.0
    assert jun_items[0]["description"] == "Aluguel Unificado"
    assert sep_items == []

    # Validation: cannot set effective_until before series start
    invalid_end = client.put(
        f"/fixed_transactions/{tx_id}",
        json={"effective_until": "2025-12", "scope": "all"},
        headers=headers,
    )
    assert invalid_end.status_code == 422


def test_delete_fixed_transaction_across_all_three_scopes_and_anti_idor(
    client: TestClient,
) -> None:
    token_a = register_user(client, "scopes-del-a@finrott.com")
    token_b = register_user(client, "scopes-del-b@finrott.com")
    headers_a = {"Authorization": token_a}
    headers_b = {"Authorization": token_b}

    res = client.post(
        "/fixed_transactions",
        json={
            "description": "Internet",
            "amount": 100.0,
            "category": "Assinaturas",
            "date": "2026-01-10",
            "effective_from": "2026-01",
        },
        headers=headers_a,
    )
    tx_id = res.json()["id"]

    # Anti-IDOR check on scoped PUT and DELETE
    assert (
        client.put(
            f"/fixed_transactions/{tx_id}",
            json={"amount": 1.0, "scope": "this_month", "month": 2, "year": 2026},
            headers=headers_b,
        ).status_code
        == 404
    )
    assert (
        client.delete(
            f"/fixed_transactions/{tx_id}?scope=from_this_month&month=2&year=2026",
            headers=headers_b,
        ).status_code
        == 404
    )

    # 1. Skip only Feb 2026 ("this_month" middle split)
    del_feb = client.delete(
        f"/fixed_transactions/{tx_id}?scope=this_month&month=2&year=2026",
        headers=headers_a,
    )
    assert del_feb.status_code == 204
    assert client.get("/categories/fixed_transactions?month=1&year=2026", headers=headers_a).json() == {
        "total_amount": 100.0
    }
    assert client.get("/categories/fixed_transactions?month=2&year=2026", headers=headers_a).json() == {
        "total_amount": 0.0
    }
    assert client.get("/categories/fixed_transactions?month=3&year=2026", headers=headers_a).json() == {
        "total_amount": 100.0
    }

    # 2. Skip Mar 2026 on tail slice (start-edge trim [2026-03, NULL] -> [2026-04, NULL])
    mar_slice_id = client.get("/fixed_transactions?month=3&year=2026", headers=headers_a).json()[0]["id"]
    del_mar = client.delete(
        f"/fixed_transactions/{mar_slice_id}?scope=this_month&month=3&year=2026",
        headers=headers_a,
    )
    assert del_mar.status_code == 204
    assert client.get("/categories/fixed_transactions?month=3&year=2026", headers=headers_a).json() == {
        "total_amount": 0.0
    }
    assert client.get("/categories/fixed_transactions?month=4&year=2026", headers=headers_a).json() == {
        "total_amount": 100.0
    }

    # 3. Cancel from Jun 2026 onward ("from_this_month")
    apr_slice_id = client.get("/fixed_transactions?month=4&year=2026", headers=headers_a).json()[0]["id"]
    del_from_jun = client.delete(
        f"/fixed_transactions/{apr_slice_id}?scope=from_this_month&month=6&year=2026",
        headers=headers_a,
    )
    assert del_from_jun.status_code == 204
    assert client.get("/categories/fixed_transactions?month=5&year=2026", headers=headers_a).json() == {
        "total_amount": 100.0
    }
    assert client.get("/categories/fixed_transactions?month=6&year=2026", headers=headers_a).json() == {
        "total_amount": 0.0
    }

    # 4. Delete all occurrences across the series ("all")
    del_all = client.delete(
        f"/fixed_transactions/{tx_id}?scope=all",
        headers=headers_a,
    )
    assert del_all.status_code == 204
    assert client.get("/fixed_transactions", headers=headers_a).json() == []

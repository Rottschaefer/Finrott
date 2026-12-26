from fastapi.testclient import TestClient


def register_user(client: TestClient, email: str) -> str:
    res = client.post(
        "/users",
        json={"user": {"name": "User", "email": email, "password": "password123"}},
    )
    return res.json()["token"]


def test_transactions_and_category_aggregations(client: TestClient) -> None:
    token = register_user(client, "tx@finrott.com")
    headers = {"Authorization": token}

    # 1. Criação individual com barra final `/transactions/` (exatamente como transactionsRequests.js)
    single_res = client.post(
        "/transactions/",
        json={
            "transactions": [
                {
                    "description": "Mercado",
                    "amount": 250.50,
                    "category": "Alimentação",
                    "category_id": "cat-food",
                    "date": "2026-12-10",
                }
            ]
        },
        headers=headers,
    )
    assert single_res.status_code == 201
    tx1 = single_res.json()
    assert isinstance(tx1, dict)
    assert tx1["description"] == "Mercado"

    # 2. Criação em lote (retorna lista)
    batch_res = client.post(
        "/transactions",
        json={
            "transactions": [
                {
                    "description": "Restaurante",
                    "amount": 149.50,
                    "category": "Alimentação",
                    "category_id": "cat-food",
                    "date": "2026-12-15",
                },
                {
                    "description": "Uber",
                    "amount": 45.00,
                    "category": "Transporte",
                    "category_id": "cat-transport",
                    "date": "2026-12-18",
                },
                {
                    "description": "Mês anterior",
                    "amount": 999.00,
                    "category": "Alimentação",
                    "category_id": "cat-food",
                    "date": "2026-11-20",
                },
            ]
        },
        headers=headers,
    )
    assert batch_res.status_code == 201
    assert isinstance(batch_res.json(), list)
    assert len(batch_res.json()) == 3

    # 3. Agregação mensal por categoria ordenada por total_amount DESC
    agg_res = client.get("/categories/transactions?month=12&year=2026", headers=headers)
    assert agg_res.status_code == 200
    amounts = agg_res.json()["amountsPerCategory"]
    assert len(amounts) == 2
    assert amounts[0] == {
        "category_id": "cat-food",
        "category": "Alimentação",
        "total_amount": 400.0,
    }
    assert amounts[1] == {
        "category_id": "cat-transport",
        "category": "Transporte",
        "total_amount": 45.0,
    }

    # 4. Listagem filtrada por categoria no mês/ano
    per_cat_res = client.get(
        "/categories/transactions/cat-food?month=12&year=2026",
        headers=headers,
    )
    assert per_cat_res.status_code == 200
    assert len(per_cat_res.json()["transactionsPerCategory"]) == 2

    # 5. Edição no formato de TransactionInfoPopUp.js (`{ transactions: [{...}] }`) e exclusão
    upd_res = client.put(
        f"/transactions/{tx1['id']}",
        json={
            "transactions": [
                {
                    "description": "Supermercado Atualizado",
                    "amount": 300.0,
                    "category": "Alimentação",
                    "category_id": "cat-food",
                    "date": "2026-12-10",
                }
            ]
        },
        headers=headers,
    )
    assert upd_res.status_code == 200
    assert upd_res.json()["description"] == "Supermercado Atualizado"

    del_res = client.delete(f"/transactions/{tx1['id']}", headers=headers)
    assert del_res.status_code == 204


def test_fixed_transactions_and_user_isolation(client: TestClient) -> None:
    token_a = register_user(client, "usera@finrott.com")
    token_b = register_user(client, "userb@finrott.com")
    headers_a = {"Authorization": token_a}
    headers_b = {"Authorization": token_b}

    # Custos fixos com barra final `/fixed_transactions/` (como enviado pelo front)
    fx1 = client.post(
        "/fixed_transactions/",
        json={
            "description": "Aluguel",
            "amount": 1800.0,
            "category": "Moradia",
            "date": "2026-12-05",
        },
        headers=headers_a,
    )
    assert fx1.status_code == 201
    fx_id = fx1.json()["id"]

    client.post(
        "/fixed_transactions/",
        json={
            "description": "Internet",
            "amount": 120.5,
            "category": "Moradia",
            "date": "2026-12-10",
        },
        headers=headers_a,
    )

    sum_res = client.get(
        "/categories/fixed_transactions?month=12&year=2026",
        headers=headers_a,
    )
    assert sum_res.status_code == 200
    assert sum_res.json() == {"total_amount": 1920.5}

    # Isolamento anti-IDOR: User B não vê nem altera dados de User A
    assert client.get("/fixed_transactions", headers=headers_b).json() == []
    assert client.get("/categories/fixed_transactions", headers=headers_b).json() == {
        "total_amount": 0.0
    }
    assert client.get(f"/fixed_transactions/{fx_id}", headers=headers_b).status_code == 404
    assert (
        client.put(
            f"/fixed_transactions/{fx_id}",
            json={"amount": 1.0},
            headers=headers_b,
        ).status_code
        == 404
    )
    assert client.delete(f"/fixed_transactions/{fx_id}", headers=headers_b).status_code == 404

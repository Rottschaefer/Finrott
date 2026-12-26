from fastapi.testclient import TestClient


def register_user(client: TestClient, email: str, name: str = "Tester") -> str:
    res = client.post(
        "/users",
        json={"user": {"name": name, "email": email, "password": "password123"}},
    )
    assert res.status_code == 201
    return res.json()["token"]


def test_accounts_crud_preserves_id_and_primary_color(client: TestClient) -> None:
    token = register_user(client, "conta@finrott.com")
    headers = {"Authorization": token}

    # Criação no formato exato de AddAccountPopUp.js
    create_res = client.post(
        "/accounts",
        json={
            "account": {
                "bank_name": "Nubank",
                "balance": 2450.5,
                "primary_color": "820AD1",
            }
        },
        headers=headers,
    )
    assert create_res.status_code == 201
    account = create_res.json()
    assert account["id"] is not None
    assert account["bank_name"] == "Nubank"
    assert account["balance"] == 2450.5
    assert account["primary_color"] == "820AD1"

    # Conta sem primary_color (bank_id = None) ainda preserva `id` intacto no LEFT JOIN
    second_res = client.post(
        "/accounts",
        json={"account": {"bank_name": "Carteira", "balance": 100.0}},
        headers=headers,
    )
    assert second_res.status_code == 201
    second_id = second_res.json()["id"]
    assert second_id != account["id"]

    list_res = client.get("/accounts", headers=headers)
    assert list_res.status_code == 200
    items = list_res.json()
    assert len(items) == 2
    assert {item["id"] for item in items} == {account["id"], second_id}

    # Atualização
    upd_res = client.put(
        f"/accounts/{account['id']}",
        json={"account": {"balance": 3000.0}},
        headers=headers,
    )
    assert upd_res.status_code == 200
    assert upd_res.json()["balance"] == 3000.0

    # Exclusão remove apenas a conta, mantendo o usuário intacto (regressão do bug set_account do Rails)
    del_res = client.delete(f"/accounts/{account['id']}", headers=headers)
    assert del_res.status_code == 204
    assert client.get("/users/me", headers=headers).status_code == 200
    assert len(client.get("/accounts", headers=headers).json()) == 1


def test_accounts_user_isolation_and_banks_crud(client: TestClient) -> None:
    token_a = register_user(client, "alice@finrott.com")
    token_b = register_user(client, "bob@finrott.com")

    acc_a = client.post(
        "/accounts",
        json={"account": {"bank_name": "Itaú", "balance": 5000}},
        headers={"Authorization": token_a},
    ).json()

    # Bob não vê nem consegue alterar/excluir a conta de Alice
    assert client.get("/accounts", headers={"Authorization": token_b}).json() == []
    assert client.get(f"/accounts/{acc_a['id']}", headers={"Authorization": token_b}).status_code == 404
    assert client.delete(f"/accounts/{acc_a['id']}", headers={"Authorization": token_b}).status_code == 404

    # CRUD básico de /banks
    bank_res = client.post(
        "/banks",
        json={"bank": {"name": "Inter", "primary_color": "FF7A00"}},
        headers={"Authorization": token_a},
    )
    assert bank_res.status_code == 201
    bank_id = bank_res.json()["id"]
    assert client.get(f"/banks/{bank_id}", headers={"Authorization": token_a}).status_code == 200

    # Validação de primary_color contra CSS injection (aceita hex 3 ou 6 dígitos com/sem #)
    bad_color = client.post(
        "/accounts",
        json={
            "account": {
                "bank_name": "Evil Bank",
                "balance": 10,
                "primary_color": "820AD1; color: red",
            }
        },
        headers={"Authorization": token_a},
    )
    assert bad_color.status_code == 422

    short_hex = client.post(
        "/accounts",
        json={
            "account": {
                "bank_name": "Short Hex",
                "balance": 20,
                "primary_color": "#abc",
            }
        },
        headers={"Authorization": token_a},
    )
    assert short_hex.status_code == 201
    assert short_hex.json()["primary_color"] == "abc"


def test_account_custom_name_and_color_override_and_validation(client: TestClient) -> None:
    token = register_user(client, "custom@finrott.com")
    headers = {"Authorization": token}

    created = client.post(
        "/accounts",
        json={"account": {"bank_name": "Banco Original", "balance": 500.0, "primary_color": "820AD1"}},
        headers=headers,
    )
    assert created.status_code == 201
    account = created.json()
    bank_id = account["bank_id"]

    # Validação rejeita CSS injection e nome > 120 chars
    assert (
        client.put(
            f"/accounts/{account['id']}",
            json={"account": {"custom_primary_color": "820AD1; color: red"}},
            headers=headers,
        ).status_code
        == 422
    )
    assert (
        client.put(
            f"/accounts/{account['id']}",
            json={"account": {"custom_name": "A" * 121}},
            headers=headers,
        ).status_code
        == 422
    )

    # Atualiza overrides sem alterar `banks` compartilhada
    updated = client.put(
        f"/accounts/{account['id']}",
        json={"account": {"custom_name": "Meu Banco", "custom_primary_color": "#F4F4F5"}},
        headers=headers,
    )
    assert updated.status_code == 200
    data = updated.json()
    assert data["bank_name"] == "Meu Banco"
    assert data["primary_color"] == "F4F4F5"
    assert data["custom_name"] == "Meu Banco"
    assert data["custom_primary_color"] == "F4F4F5"
    assert data["default_bank_name"] == "Banco Original"
    assert data["default_primary_color"] == "820AD1"
    assert data["is_synced"] is False

    shared_bank = client.get(f"/banks/{bank_id}", headers=headers).json()
    assert shared_bank["primary_color"] == "820AD1"

# Finrott Backend (FastAPI)

API REST do **Finrott** construída com **Python 3.12 + FastAPI + SQLModel**, mantendo compatibilidade direta com o banco PostgreSQL de produção (Heroku) e com o frontend React em `../frontend`.

## Estrutura

```text
app/
├── main.py                  # Ponto de entrada FastAPI, CORS, /up e registro dos routers
├── config.py                # Leitura de variáveis de ambiente (.env / Heroku)
├── database.py              # Conexão SQLModel (PostgreSQL ou SQLite) e sessão por request
├── security.py              # Senhas bcrypt ($2a$/$2b$) e autenticação JWT
├── models.py                # Tabelas do banco (users, accounts, banks, transactions, fixed_transactions)
├── schemas.py               # Contratos JSON de entrada e saída (compatíveis com o frontend)
└── routers/
    ├── auth.py              # POST /auth/login
    ├── users.py             # POST /users, GET /users/me
    ├── accounts.py          # CRUD /accounts
    ├── banks.py             # CRUD /banks
    ├── transactions.py      # CRUD /transactions e agregações /categories/transactions
    └── fixed_transactions.py# CRUD /fixed_transactions e soma /categories/fixed_transactions
```

## Desenvolvimento Local

1. **(Opcional) Subir PostgreSQL via Docker na raiz do monorepo:**
   ```bash
   docker compose up -d
   ```

2. **Configurar variáveis locais:**
   ```bash
   cd backend
   cp .env.example .env
   ```

3. **Instalar dependências e subir a API com reload automático:**
   ```bash
   uv sync
   uv run uvicorn app.main:app --reload --port 8000
   ```
   - Documentação interativa (Swagger): `http://localhost:8000/docs`
   - Healthcheck: `http://localhost:8000/up`

## Rodando os Testes

Os testes usam SQLite em memória (não precisam do Docker ligado):

```bash
cd backend
uv run pytest -v
```

# Finrott

Finrott is a personal finance and expense tracking web application built as a full-stack monorepo. It enables users to manage bank accounts, categorize variable monthly transactions, track recurring fixed expenses, and visualize spending distribution per category.

## Live Environment & Documentation

- **Web Application (Vercel):** https://finrott.vercel.app
- **Application Requirements & Product Roadmap:** [REQUIREMENTS.md](./REQUIREMENTS.md)
- **Database Schema (auto-generated):** [docs/database.md](./docs/database.md)
- **Agent Engineering & Security Guidelines:** [AGENTS.md](./AGENTS.md)
- **Architecture Decision Records (ADRs):** [docs/adr/](./docs/adr/README.md)

---

## Tech Stack

### Frontend (`frontend/`)
- **Runtime & Build:** Node.js 24.x LTS, Vite 7
- **UI & State:** React 18, React Router 7, Styled Components 5, React Icons
- **HTTP Client:** Axios 1.x
- **Testing:** Vitest 5, React Testing Library 16, JSDOM

### Backend (`backend/`)
- **Runtime & Package Manager:** Python 3.12, `uv`
- **Web Framework & Server:** FastAPI, Uvicorn
- **ORM & Validation:** SQLModel (SQLAlchemy 2.0 + Pydantic v2), Psycopg 3
- **Authentication & Security:** JWT (`PyJWT`, HS256) and `bcrypt` password hashing
- **Database:** PostgreSQL 16 (production & local Docker), SQLite in-memory (automated test suite)
- **Testing:** Pytest, FastAPI `TestClient`

---

## System Architecture & Monorepo Structure

Both frontend and backend live in a single Git repository and deploy independently from the `main` branch.

```mermaid
flowchart LR
    subgraph Repo["GitHub Monorepo (Finrott)"]
        FE_DIR["frontend/"]
        BE_DIR["backend/"]
    end

    subgraph Prod["Production Infrastructure"]
        VERCEL["Vercel (Static SPA)"]
        HEROKU["Heroku Dyno (FastAPI / Uvicorn)"]
        PG[("Heroku PostgreSQL")]
    end

    USER["Browser Client"]

    FE_DIR -- "Root Directory: frontend" --> VERCEL
    BE_DIR -- "APP_BASE=backend + uv" --> HEROKU
    USER -- "HTTPS" --> VERCEL
    USER -- "REST JSON + JWT" --> HEROKU
    HEROKU -- "SQLModel / Psycopg 3" --> PG
```

### Directory Layout

```text
Finrott/
├── AGENTS.md                        # Mandatory engineering, security, and DB workflow rules
├── docker-compose.yml               # Local PostgreSQL 16 container with persistent volume
├── README.md                        # Monorepo architecture, setup, and deployment guide
├── REQUIREMENTS.md                  # Product requirements, domain rules, quality gates, and roadmap
├── docs/
│   ├── database.md                  # Auto-generated ER diagram, constraints, and migration history
│   └── adr/                         # Architecture Decision Records (English)
├── frontend/                        # React + Vite single-page application
│   ├── .nvmrc                       # Pins Node.js 24 for local development
│   ├── index.html                   # Vite HTML entry point
│   ├── package.json                 # Frontend dependencies, scripts, and engines.node (24.x)
│   ├── vercel.json                  # SPA client-side routing rewrite rules
│   ├── vite.config.js               # Vite build, JSX loader, and Vitest configuration
│   ├── e2e/                         # Playwright E2E and visual regression specs
│   └── src/
│       ├── App.js                   # Root layout and navigation shell
│       ├── constants.js             # API base URL configuration
│       ├── globalStyles.js          # Pixel-art theme tokens and global CSS
│       ├── Assets/                  # Category metadata, icons, and static assets
│       ├── Components/              # Reusable UI cards, charts, modals, and navigation
│       ├── Pages/                   # Route views (Login, SignUp, Expenses, Accounts, Category)
│       ├── Requests/                # Axios API client modules
│       ├── Routes/                  # React Router configuration and navigation helpers
│       ├── utils/                   # Color presets, currency formatting, caching, and token helpers
│       └── tests/                   # Vitest component, auth, and router integration tests
└── backend/                         # Python 3.12 + FastAPI REST API
    ├── .python-version              # Pins Python 3.12
    ├── .env.example                 # Template for local environment variables
    ├── Dockerfile                   # Container image build using Python 3.12 slim and uv
    ├── Procfile                     # Heroku web process definition (Uvicorn)
    ├── pyproject.toml               # Python project metadata, dependencies, and pytest config
    ├── uv.lock                      # Deterministic dependency lockfile consumed by uv and Heroku
    ├── alembic/                     # Idempotent SQLModel schema migrations (0001..0004)
    ├── scripts/
    │   └── generate_db_schema_doc.py# Auto-generates docs/database.md from SQLModel.metadata
    ├── app/
    │   ├── main.py                  # FastAPI application entrypoint, lifespan, CORS, and /up
    │   ├── config.py                # Environment settings and DATABASE_URL normalization
    │   ├── database.py              # SQLModel engine and per-request session dependency
    │   ├── feature_flags.py         # Per-user database feature flags (FeatureFlag enum)
    │   ├── rate_limit.py            # Request rate limiting helpers
    │   ├── security.py              # Bcrypt hashing, JWT encoding/decoding, and APIKeyHeader guard
    │   ├── models.py                # SQLModel database table definitions
    │   ├── schemas.py               # Pydantic request/response schemas and input validation
    │   ├── services/                # Pluggy API client and account/credit card sync services
    │   └── routers/
    │       ├── auth.py              # Login with credentials or existing JWT token
    │       ├── users.py             # User registration and authenticated profile (/users/me)
    │       ├── banks.py             # Shared financial institution visual metadata CRUD
    │       ├── accounts.py          # Accounts, credit card summaries, Pluggy sync, and customization
    │       ├── transactions.py      # Variable transactions CRUD and monthly category aggregations
    │       └── fixed_transactions.py# Recurring monthly expenses CRUD and total aggregation
    └── tests/                       # Pytest suite (auth, accounts, Pluggy sync, schema drift, etc.)
```

---

## Database Schema

The full, **auto-generated** entity-relationship diagram, constraints table, domain invariants, and Alembic migration history live in [docs/database.md](./docs/database.md).

Core tables include `users`, `banks`, `accounts`, `credit_cards`, `pluggy_items`, `user_feature_flags`, `transactions`, and `fixed_transactions`. All multi-tenant queries filter strictly by the authenticated `user_id`, and cash assets (`accounts`) stay separated from credit card liabilities (`credit_cards`).

Whenever `backend/app/models.py` or Alembic migrations change, regenerate the schema doc:

```bash
cd backend
uv run python scripts/generate_db_schema_doc.py
```

---

## API Endpoints Overview

All endpoints except `GET /up`, `POST /users`, and credential-based `POST /auth/login` require a valid JWT passed in the `Authorization` header.

| Method | Path | Auth | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/up` | Public | Healthcheck endpoint returning `{"status": "ok"}` |
| `POST` | `/users` | Public | Register a new user and return a signed JWT |
| `GET` | `/users/me` | Required | Retrieve the authenticated user's public profile |
| `POST` | `/auth/login` | Public / Token | Authenticate via credentials or refresh session via `Authorization` header |
| `GET` | `/accounts` | Required | List authenticated user's accounts (with synced credit card summaries) and effective name/color metadata |
| `POST` | `/accounts` | Required | Create a bank account for the authenticated user |
| `POST` | `/accounts/sync` | Required | Trigger an immediate Pluggy sync for the user's connected items (gated by `pluggy_sync`) |
| `GET / POST` | `/accounts/connections` | Required | List or register Pluggy item connections owned by the user |
| `DELETE` | `/accounts/connections/{connection_id}` | Required | Disconnect a Pluggy item and remove its synced accounts and credit cards |
| `PUT / PATCH / DELETE` | `/accounts/credit-items/{pluggy_item_id}` | Required | Customize (`custom_name`, `custom_primary_color`) or delete a credit-only Pluggy item |
| `GET / PUT / PATCH / DELETE` | `/accounts/{account_id}` | Required | Retrieve, update/customize, or delete an account owned by the user |
| `GET / POST` | `/banks` | Required | List or create shared bank visual metadata records |
| `GET / PUT / PATCH / DELETE` | `/banks/{bank_id}` | Required | Retrieve, update, or delete a shared bank metadata record |
| `GET` | `/transactions` | Required | List all variable transactions belonging to the authenticated user |
| `POST` | `/transactions` | Required | Create a single transaction or a batch (`{ transactions: [...] }`) |
| `GET / PUT / DELETE` | `/transactions/{transaction_id}` | Required | Retrieve, update, or delete a transaction owned by the user |
| `GET` | `/categories/transactions` | Required | Sum variable expenses grouped by category for `?month=M&year=Y` |
| `GET` | `/categories/transactions/{category_id}` | Required | List variable transactions in a specific category for `?month=M&year=Y` |
| `GET / POST` | `/fixed_transactions` | Required | List or create recurring monthly fixed expenses |
| `GET / PUT / DELETE` | `/fixed_transactions/{fixed_id}` | Required | Retrieve, update, or delete a fixed expense owned by the user |
| `GET` | `/categories/fixed_transactions` | Required | Return `{ total_amount }` across the user's recurring fixed expenses |

---

## Local Development

### Prerequisites
- **Node.js `24.x`** (managed via `nvm`)
- **Python `3.12+`** and **`uv`** (`https://docs.astral.sh/uv/`)
- **Docker & Docker Compose** (optional, recommended for running local PostgreSQL 16)

### 1. Start Local PostgreSQL
From the repository root:

```bash
docker compose up -d
```

This starts a `postgres:16-alpine` instance on `localhost:5432` (`finrott` / `finrott`, database `finrott_dev`).

### 2. Run the Backend (`backend/`)

```bash
cd backend
cp .env.example .env
uv sync
uv run uvicorn app.main:app --reload --port 8000
```

The API will be available at `http://localhost:8000` (Swagger UI at `http://localhost:8000/docs`).
If you prefer developing without Docker, change `DATABASE_URL` in `backend/.env` to `sqlite:///./dev.db`.

### 3. Run the Frontend (`frontend/`)

In a second terminal:

```bash
cd frontend
nvm use
npm install
VITE_API_BASE_URL=http://localhost:8000 npm run dev
```

The web app will start on `http://localhost:3000`.

---

## Running Automated Tests

Both test suites run completely offline without requiring Docker or external services.

### Backend Tests (Pytest + In-Memory SQLite)

```bash
cd backend
uv run pytest -v
```

### Frontend Tests (Vitest + React Testing Library)

```bash
cd frontend
npm test
```

---

## Environment Variables

### Backend (`backend/.env` / Heroku Config Vars)

| Variable | Required | Description |
| :--- | :--- | :--- |
| `DATABASE_URL` | Yes | PostgreSQL connection URL (`postgres://` URLs from Heroku are automatically normalized to `postgresql+psycopg://`) |
| `JWT_KEY` | Yes | Secret key (minimum 32 bytes recommended) used to sign and verify JWT tokens |
| `JWT_EXPIRATION_DAYS` | No | Validity window (in days) for issued JWT tokens (defaults to `30`) |
| `CORS_ORIGINS` | No | Comma-separated list of allowed frontend CORS origins |
| `AUTO_CREATE_TABLES` | No | Runs non-destructive `SQLModel.metadata.create_all` on startup in local development |
| `PLUGGY_CLIENT_ID` | No | Optional Pluggy application Client ID (leaving blank disables outbound Pluggy sync) |
| `PLUGGY_CLIENT_SECRET` | No | Optional Pluggy application Client Secret |
| `PLUGGY_API_BASE_URL` | No | Pluggy API base URL (defaults to `https://api.pluggy.ai`) |
| `PLUGGY_SYNC_TTL_SECONDS` | No | Auto-sync cache window in seconds for `GET /accounts` (defaults to `3600`) |
| `PLUGGY_TIMEOUT_SECONDS` | No | Upstream HTTP timeout in seconds for Pluggy requests (defaults to `8.0`) |
| `APP_BASE` | Heroku only | Set to `backend` so `heroku-buildpack-monorepo` deploys `backend/` as the app root |

### Frontend (`frontend/.env` / Vercel Environment Variables)

| Variable | Required | Description |
| :--- | :--- | :--- |
| `VITE_API_BASE_URL` | Yes | Base URL of the FastAPI backend |

---

## Deployment Architecture

Because both applications share a single repository, each cloud provider is configured to build exclusively from its respective subdirectory whenever changes are merged into `main`.

### Frontend Deployment (Vercel)
1. **Repository Integration:** Connected directly to `Rottschaefer/Finrott` on GitHub.
2. **Root Directory:** Configured to `frontend` in Vercel Project Settings.
3. **Node.js Version:** Locked to **Node.js `24.x`** via `"engines": { "node": "24.x" }` in `frontend/package.json`.
4. **Build & Output:** Runs `npm run build` (`vite build`), outputting static assets to `frontend/build`, with `frontend/vercel.json` handling client-side SPA rewrites to `/index.html`.

### Backend Deployment (Heroku)
1. **Repository Integration:** Connected to `Rottschaefer/Finrott` on GitHub.
2. **Monorepo Subdirectory Extraction:** Heroku does not provide a native Root Directory setting in the UI, so the app uses chained buildpacks in the following exact order:
   - **Buildpack 1:** `https://github.com/lstoll/heroku-buildpack-monorepo` combined with Config Var `APP_BASE=backend`, which promotes `backend/` to the build root at compile time.
   - **Buildpack 2:** `heroku/python`, which detects `.python-version` (`3.12`), `pyproject.toml`, and `uv.lock`, installing dependencies natively with **`uv`**.
3. **Process & Database:** Heroku attaches the managed PostgreSQL add-on via `DATABASE_URL` and launches the web dyno defined in `backend/Procfile`:
   ```text
   web: uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}
   ```

---

## Author

- **Eduardo Rottschaefer Oliveira** — [LinkedIn](https://www.linkedin.com/in/eduardo-rottschaefer)

## License

MIT License.

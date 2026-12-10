# Finrott

Finrott is a personal finance and expense tracking web application built as a full-stack monorepo. It enables users to manage bank accounts, categorize variable monthly transactions, track recurring fixed expenses, and visualize spending distribution per category.

## Live Environment

- **Web Application (Vercel):** https://finrott.vercel.app
- **API Interactive Documentation (Swagger UI on Heroku):** https://finrott-backend-rails-0065747041b6.herokuapp.com/docs
- **API Healthcheck:** https://finrott-backend-rails-0065747041b6.herokuapp.com/up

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
├── docker-compose.yml               # Local PostgreSQL 16 container with persistent volume
├── README.md                        # Monorepo documentation
├── frontend/                        # React + Vite single-page application
│   ├── .nvmrc                       # Pins Node.js 24 for local development
│   ├── index.html                   # Vite HTML entry point
│   ├── package.json                 # Frontend dependencies, scripts, and engines.node (24.x)
│   ├── vercel.json                  # SPA client-side routing rewrite rules
│   ├── vite.config.js               # Vite build, JSX loader, and Vitest configuration
│   └── src/
│       ├── App.js                   # Root layout and navigation shell
│       ├── constants.js             # API base URL configuration
│       ├── globalStyles.js          # Pixel-art theme tokens and global CSS
│       ├── Assets/                  # Category metadata, icons, and static assets
│       ├── Components/              # Reusable UI cards, charts, modals, and navigation
│       ├── Pages/                   # Route views (Login, SignUp, Expenses, Accounts, Category)
│       ├── Requests/                # Axios API client modules
│       ├── Routes/                  # React Router configuration and navigation helpers
│       └── tests/                   # Vitest component, auth, and router integration tests
└── backend/                         # Python 3.12 + FastAPI REST API
    ├── .python-version              # Pins Python 3.12
    ├── .env.example                 # Template for local environment variables
    ├── Dockerfile                   # Container image build using Python 3.12 slim and uv
    ├── Procfile                     # Heroku web process definition (Uvicorn)
    ├── pyproject.toml               # Python project metadata, dependencies, and pytest config
    ├── uv.lock                      # Deterministic dependency lockfile consumed by uv and Heroku
    ├── app/
    │   ├── main.py                  # FastAPI application entrypoint, lifespan, CORS, and /up
    │   ├── config.py                # Environment settings and DATABASE_URL normalization
    │   ├── database.py              # SQLModel engine and per-request session dependency
    │   ├── security.py              # Bcrypt hashing, JWT encoding/decoding, and auth guard
    │   ├── models.py                # SQLModel database table definitions
    │   ├── schemas.py               # Pydantic request/response schemas
    │   └── routers/
    │       ├── auth.py              # Login with credentials or existing JWT token
    │       ├── users.py             # User registration and authenticated profile (/users/me)
    │       ├── accounts.py          # User bank accounts CRUD merged with bank visual metadata
    │       ├── banks.py             # Financial institutions metadata CRUD
    │       ├── transactions.py      # Variable transactions CRUD and monthly category aggregations
    │       └── fixed_transactions.py# Recurring monthly expenses CRUD and total aggregation
    └── tests/
        ├── conftest.py              # Isolated in-memory SQLite session and TestClient fixtures
        ├── test_auth_users.py       # Registration, login, JWT/bcrypt compatibility, and auth checks
        ├── test_accounts.py         # Account CRUD, card color association, and user isolation
        └── test_transactions.py     # Single/batch transactions, monthly aggregations, and anti-IDOR
```

---

## Database Schema

The PostgreSQL database stores users, bank metadata, user accounts, variable dated transactions, and recurring fixed monthly transactions. All multi-tenant queries enforce strict filtering by the authenticated user ID.

```mermaid
erDiagram
    users {
        int id PK
        varchar name
        varchar email UK
        varchar password_digest
        timestamp created_at
        timestamp updated_at
    }

    banks {
        int id PK
        varchar name
        varchar primary_color
        varchar institution_url
        varchar institution_image_url
        timestamp created_at
        timestamp updated_at
    }

    accounts {
        int id PK
        int user_id FK
        int bank_id FK
        varchar bank_name
        float balance
        timestamp created_at
        timestamp updated_at
    }

    transactions {
        int id PK
        varchar user_id FK
        varchar pluggy_id
        text description
        varchar currency_code
        numeric amount
        timestamp date
        varchar category
        varchar category_id
        varchar account_pluggy_id
        varchar status
        varchar transaction_type
        varchar merchant_business_name
        varchar merchant_category
        timestamp created_at
        timestamp updated_at
    }

    fixed_transactions {
        int id PK
        varchar user_id FK
        varchar category
        varchar description
        float amount
        varchar date
        timestamp created_at
        timestamp updated_at
    }

    users ||--o{ accounts : "owns"
    banks |o--o{ accounts : "styles"
    users ||--o{ transactions : "records"
    users ||--o{ fixed_transactions : "schedules"
```

### Schema Notes
- **`users`:** Stores lowercase-normalized unique emails and `bcrypt` password hashes (`password_digest`, supporting both `$2a$` and `$2b$` prefixes).
- **`accounts` and `banks`:** Each account belongs to a user (`accounts.user_id`) and optionally links to a `banks` row (`accounts.bank_id`) via a `LEFT OUTER JOIN` to resolve visual card attributes such as `primary_color` without duplicating institution metadata.
- **`transactions` vs. `fixed_transactions`:** Variable transactions are queried within `[month_start, next_month_start)` bounds on `transactions.date` and aggregated per `(category_id, category)`, whereas `fixed_transactions` represent recurring monthly commitments summed across active records for the user.
- **Legacy Column Compatibility:** Because the PostgreSQL database originated from an earlier Rails schema, `accounts.user_id` is stored as `INTEGER` while `transactions.user_id` and `fixed_transactions.user_id` are stored as `VARCHAR`, and timestamps use `TIMESTAMP WITHOUT TIME ZONE` (`NaiveDatetime` in SQLModel).

---

## API Endpoints Overview

All endpoints except `GET /up`, `POST /users`, and credential-based `POST /auth/login` require a valid JWT passed in the `Authorization` header (supports both `Authorization: Bearer <token>` and `Authorization: <token>`).

| Method | Path | Auth | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/up` | Public | Healthcheck endpoint returning `{"status": "ok"}` |
| `POST` | `/users` | Public | Register a new user and return a signed JWT |
| `GET` | `/users/me` | Required | Retrieve the authenticated user's public profile |
| `POST` | `/auth/login` | Public / Token | Authenticate via `{ auth: { email, password } }` or refresh via `Authorization` header |
| `GET` | `/accounts` | Required | List authenticated user's accounts joined with bank color metadata |
| `POST` | `/accounts` | Required | Create a bank account (automatically links or creates bank color metadata) |
| `GET / PUT / DELETE` | `/accounts/{account_id}` | Required | Retrieve, update, or delete an account owned by the user |
| `GET / POST` | `/banks` | Required | List or create bank metadata records |
| `GET / PUT / DELETE` | `/banks/{bank_id}` | Required | Retrieve, update, or delete a bank metadata record |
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

| Variable | Required | Default | Description |
| :--- | :--- | :--- | :--- |
| `DATABASE_URL` | Yes | `postgresql+psycopg://finrott:finrott@localhost:5432/finrott_dev` | Database connection URL (`postgres://` URLs from Heroku are automatically normalized to `postgresql+psycopg://`) |
| `JWT_KEY` | Yes | Dev fallback | HMAC-SHA256 secret key used to sign and verify JWT tokens |
| `JWT_EXPIRATION_DAYS` | No | `30` | Validity window (in days) for newly issued JWT tokens |
| `CORS_ORIGINS` | No | `*` | Comma-separated list of allowed CORS origins (or `*`) |
| `AUTO_CREATE_TABLES` | No | `true` | Runs non-destructive `SQLModel.metadata.create_all` on startup |
| `APP_BASE` | Heroku only | `backend` | Instructs `heroku-buildpack-monorepo` to deploy `backend/` as the app root |

### Frontend (`frontend/.env` / Vercel Environment Variables)

| Variable | Required | Default | Description |
| :--- | :--- | :--- | :--- |
| `VITE_API_BASE_URL` | No | Production Heroku URL | Base URL of the FastAPI backend |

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

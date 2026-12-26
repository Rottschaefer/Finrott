# Finrott — Application Requirements Specification

This document is the living product, domain, and quality specification for **Finrott**, a personal finance and monthly expense tracking web application.

- **Sections 1–4** define the **Current Baseline** — capabilities, domain invariants, and non-functional quality gates that the application guarantees today (including client-side security hardening delivered in [PR #70](https://github.com/Rottschaefer/Finrott/pull/70) / [Issue #61](https://github.com/Rottschaefer/Finrott/issues/61)). Every pull request must preserve these invariants or explicitly update this document alongside the change.
- **Section 5** isolates the **Planned Product Roadmap** and **Explicit Non-Goals** so planned enhancements are never confused with live production behavior.
- For system architecture diagrams, database schema, environment variables, and local/cloud deployment instructions, see [README.md](./README.md).

---

## 1. Product Vision & Core Principles

Finrott provides individuals with a fast, low-friction way to track bank account balances, categorize variable monthly expenses, monitor recurring monthly fixed bills, and visualize where their money goes each month in Brazilian Reais (`BRL`).

1. **Low-Friction Monthly Clarity:** Answering *"How much have I spent this month, and in which categories?"* is always one screen away.
2. **Retro Pixel-Art Identity:** High-contrast burgundy/beige pixel-art UI (`Silkscreen`, `VT323`, and `IBM Plex Mono`) with crisp borders, tactile shadow states, and zero visual clutter.
3. **Mobile-First Ergonomics:** Mobile browsers (especially iOS Safari / WebKit) are first-class citizens alongside desktop wide-screen Split View.
4. **Strict Single-Owner Privacy:** Every financial record belongs to exactly one authenticated user and is isolated across API queries and browser caches.

---

## 2. Functional Requirements (`FR-*`) — Current Baseline

### 2.1 Authentication & Session Lifecycle (`FR-AUTH`)

| ID | Requirement | Verification / Behavior |
| :--- | :--- | :--- |
| `FR-AUTH-01` | **User Registration** | Visitors on `/signup` (`POST /users`) can create an account by providing a display name (`>= 2` characters after trimming), a valid unique email address, a password (`>= 8` characters, enforced on both frontend and backend), and a matching confirmation password. Password and confirmation inputs expose accessible show/hide visibility toggles, and live requirement feedback tracks length and match status. Successful registration returns `201 Created` with a signed JWT, stores the session token, clears any prior cached financial data, and redirects to `/expenses`. Duplicate emails and invalid payloads are rejected with `422 Unprocessable Content` and localized `pt-BR` messages. |
| `FR-AUTH-02` | **Credential Login** | Visitors on `/login` (`POST /auth/login`) can authenticate with email and password (preserving compatibility for legacy users with passwords shorter than 8 characters), with an accessible show/hide password toggle. Valid credentials return `202 Accepted` with user profile fields and a signed JWT, clear stale financial caches, and redirect to `/expenses`. Error responses (`401`, `422`, `429`, `5xx`, and network failures) are mapped to friendly `pt-BR` messages (e.g., `"E-mail ou senha incorretos."`) without exposing raw Axios strings or triggering redirect loops. |
| `FR-AUTH-03` | **Automatic Token Session Refresh** | Revisiting `/login` while a valid JWT is stored automatically refreshes the session via `POST /auth/login` (`Authorization` header) and redirects to `/expenses`. If the stored token is rejected (`401`), the client purges the stale token and caches and resets the form so the user can immediately sign in with email and password. |
| `FR-AUTH-04` | **Authenticated User Profile** | `GET /users/me` returns the authenticated user's public profile (`id`, `name`, `email`, timestamps) without exposing `password_digest` or any other user's data. |
| `FR-AUTH-05` | **Protected Route Guard & `401` Session Expiry** | Unauthenticated access to `/`, `/expenses`, `/expenses/:category`, or `/accounts` redirects to `/login`. Any authenticated API request returning `401 Unauthorized` triggers a global Axios interceptor once: it purges the stored JWT and financial caches and redirects via React Router to `/login` displaying a session-expired notice (`"Sua sessão expirou. Faça login novamente."`). |
| `FR-AUTH-06` | **Explicit Logout** | Clicking `"Sair"` in the navigation `Menu` clears the stored token and all cached financial data and navigates to `/login`. The navigation `Menu` is hidden on `/login` and `/signup`. |

### 2.2 Bank Accounts & Institution Metadata (`FR-ACC`)

| ID | Requirement | Verification / Behavior |
| :--- | :--- | :--- |
| `FR-ACC-01` | **User Account Listing** | `/accounts` (`GET /accounts`) displays all bank accounts owned by the authenticated user merged (`LEFT OUTER JOIN`) with visual metadata from `banks` (`primary_color`, `institution_url`, `institution_image_url`), formatted in `pt-BR` currency (`R$`). When the user has no accounts, an actionable empty state is shown. |
| `FR-ACC-02` | **Manual Account Creation** | Users can add an account via `AddAccountPopUp` (`POST /accounts`) with a required institution/account name, an initial `BRL` balance (defaults to `R$ 0,00`; zero and negative balances are permitted), and a choice among 6 preset card colors (`primary_color`). |
| `FR-ACC-03` | **Account Customization & Deletion** | Clicking any `AccountCard` (bank, synced, or `credit_only`) opens `EditAccountPopUp` to customize display name (`custom_name`, max `120` chars) and card color (`custom_primary_color`, 10 presets + visual native `<input type="color">` picker, strict hex validation, automatic dark-text contrast on light backgrounds), reset synced cards back to Pluggy defaults (`reset_customization: true`), or delete the account/card after inline confirmation (cleaning up linked `credit_cards` and `pluggy_items` when no `BANK` accounts remain). Balance is strictly read-only in the edit modal. Backend retains owner-scoped `GET`/`PUT`/`PATCH`/`DELETE` on `/accounts/{account_id}` and `/accounts/credit-items/{pluggy_item_id}` *(seeded read-only `/banks` catalog and transaction linking are tracked in Planned Roadmap `#48`)*. |
| `FR-ACC-04` | **Service Healthcheck** | `GET /up` is publicly accessible without authentication and returns `200 OK` with `{"status": "ok"}` for infrastructure liveness probes. |
| `FR-ACC-05` | **Pluggy `BANK` & `CREDIT` Sync (Feature-Flagged)** | When enabled per user via `user_feature_flags` (`pluggy_sync`) and server Pluggy credentials (`PLUGGY_CLIENT_ID`/`PLUGGY_CLIENT_SECRET`), `GET /accounts` transparently auto-syncs stale `pluggy_items` (`PLUGGY_SYNC_TTL_SECONDS`, default `3600`s) with a short timeout (`PLUGGY_TIMEOUT_SECONDS`, default `8.0`s) and falls back to persisted balances on upstream errors. Flag-gated endpoints expose `POST /accounts/sync` (forced refresh) and owner-scoped `GET / POST / DELETE /accounts/connections` (`?delete_accounts=false|true`, also cleaning linked `credit_cards`). `BANK` balances stay in `accounts` and `CREDIT` cards persist separately in `credit_cards` as a faithful read-only mirror (pruning cards removed upstream) while preserving user display overrides (`custom_name`, `custom_primary_color`). `GET /accounts` attaches aggregated `credit_card` data to each item's primary `BANK` account (`CHECKING_ACCOUNT` preferred, avoiding duplication across checking/savings) and exposes `credit_only` cards with `balance: null` (`—` in UI) when an item has no `BANK` account. `AccountsPage` displays the Option A stacked **`Fatura Atual`** strip (formatting due dates as `Vence dia DD` so past closed-bill dates never look overdue) and `Saldo Total` / `Faturas Abertas` summary only when at least one card is present (preserving bank-only layouts and using `max(0, balance)` for open bills total). Manual accounts remain untouched. |

### 2.3 Variable Monthly Expenses (`FR-EXP`)

| ID | Requirement | Verification / Behavior |
| :--- | :--- | :--- |
| `FR-EXP-01` | **Monthly Dashboard & Period Navigation** | `/` and `/expenses` default to the current calendar `(month, year)`, allow stepping backward and forward across months and year boundaries, expose a `"Hoje"` quick-return badge whenever viewing a non-current month, and display a hero summary of total monthly spend, fixed costs subtotal, variable expenses subtotal, and active category count. |
| `FR-EXP-02` | **Monthly Category Aggregation** | `GET /categories/transactions?month=M&year=Y` aggregates the user's variable expenses dated within `(M, Y)` by `(category_id, category)`, returning categories with positive totals ordered from highest to lowest spend. |
| `FR-EXP-03` | **Viewport-Adaptive Category Drill-Down** | Selecting a category on desktop viewports (`>= 1024px`) opens an inline right-hand **Split View** listing transactions for `(category_id, month, year)` (`GET /categories/transactions/{category_id}`). On mobile/tablet viewports (`< 1024px`), selecting a category navigates to `/expenses/:category?month=M&year=Y`. |
| `FR-EXP-04` | **Variable Expense Creation** | Users can record a variable expense via `AddTransactionPopUp` (`POST /transactions`) with a required non-empty description, a strictly positive `BRL` amount, a date (`YYYY-MM-DD`), and a category mapped from the localized taxonomy (`categories.json`). The API supports both single-item and batch (`{ transactions: [...] }`) creation. |
| `FR-EXP-05` | **Variable Expense Editing & Deletion** | Interactive transaction cards allow editing description, amount, date, or category via `TransactionInfoPopUp` (`PUT /transactions/{id}`) and deleting an entry after user confirmation (`DELETE /transactions/{id}`), immediately refreshing monthly totals and category lists. Deleting a transaction cascades its `transaction_items` and marks any linked `pluggy_transactions` as `ignored`. |
| `FR-EXP-06` | **Pluggy Pending Transactions Staging/Inbox (Feature-Flagged)** | When `pluggy_sync` is enabled (`user_feature_flags`), `GET /transactions/pending/summary` and `GET /transactions/pending` auto-sync stale `pluggy_items` via Pluggy `GET /v2/transactions` (cursor pagination, `dateFrom` 30d initial window, `createdAtFrom` minus 2-day overlap on incremental syncs, UTC → `America/Sao_Paulo` date normalization, `DEBIT` outflows only, excluding `CREDIT` inflows, `PAGAMENTO_FATURA`, and future-dated installments) into `pluggy_transactions` (`UNIQUE (user_id, pluggy_transaction_id)`). `POST /transactions/pending/sync` forces an immediate refresh. `ExpensesPage` displays the Option A banner above `HeroSummaryCard` only when `pending_count > 0` (hidden on `0` or `403`). `/expenses/pending` supports individual 1→1 approval (with editable amount/description/date/category), single/batch ignore, N→1 bundle creation (mixing Pluggy + manual items), and attaching pending item(s) to an existing `Transaction`. |
| `FR-EXP-07` | **Unified Transaction Bundles (Pluggy & Manual Items)** | Available to all authenticated users, `transaction_items` stores line items under a parent `Transaction` (`transactions` remains the single source of truth for totals — zero double-counting). `CategoryTransactionsCard` displays a subtle `[N itens]` badge when `items_count > 1`. `GET / POST / DELETE /transactions/{id}/items` allow listing, adding manual off-bank sub-items (automatically seeding a standalone transaction's original values as item #1 before appending), and removing sub-items while recalculating parent `amount` (removing the sole remaining item returns `422`; removing a Pluggy-linked item reopens it as `pending`). |

### 2.4 Recurring Fixed Monthly Expenses (`FR-FIX`)

| ID | Requirement | Verification / Behavior |
| :--- | :--- | :--- |
| `FR-FIX-01` | **Fixed Expense Creation** | Toggling `"Custo Fixo Mensal?"` in `AddTransactionPopUp` submits to `POST /fixed_transactions`, recording a recurring monthly commitment owned by the user. |
| `FR-FIX-02` | **Fixed Costs Aggregation & Listing** | `ExpensesPage` fetches `GET /categories/fixed_transactions` (`{ total_amount }`) and renders a dedicated `"Custos Fixos"` card, adding its subtotal to the monthly hero total and Donut Chart (when `> 0`). Drilling into `"Custos Fixos"` lists all records from `GET /fixed_transactions` *(current baseline sums all active user fixed expenses across months; month-scoped historical validity is tracked in Planned Roadmap `#51`)*. |
| `FR-FIX-03` | **Fixed Expense Editing & Deletion** | Users can update (`PUT /fixed_transactions/{id}`) or confirm-delete (`DELETE /fixed_transactions/{id}`) recurring fixed expenses from both the desktop Split View and `/expenses/custos-fixos`. |

### 2.5 Visualization & Client Caching (`FR-VIS`)

| ID | Requirement | Verification / Behavior |
| :--- | :--- | :--- |
| `FR-VIS-01` | **Interactive Spending Distribution Chart** | `DonutChart` renders the proportional share (`%` of total monthly spend) across `"Custos Fixos"` (when `> 0`) and each active variable expense category for the selected month. |
| `FR-VIS-02` | **User-Scoped Optimistic Cache Hydration** | `ExpensesPage` and `TransactionsPerCategoryPage` cache fetched monthly summaries and category transaction lists in `localStorage` under hashed per-user keys (`finrott:cache:<scope>:...`) so repeat visits render immediately while revalidating from the API in the background. |
| `FR-VIS-03` | **Global Privacy Mode (Value Masking)** | A single persisted eye toggle (`finrott:privacy:hideValues` in `localStorage`, synced across tabs via `storage` events) appears beside `"Contas Bancárias"` on `/accounts` and beside `"Total gasto em ..."` on `/expenses`. When enabled, monetary values across balances, `Saldo Total`, `Faturas Abertas`, `Fatura Atual`, `Limite`, monthly expense totals, `DonutChart` center values, category cards, transaction cards, pending inbox banner/totals/cards, and bundle sub-item amounts render as `R$ ••••`, while percentages, category counts, `Vence dia DD`, `—`, and explicit edit modal inputs remain visible. |

---

## 3. Business Rules & Domain Invariants (`BR-*`)

- **`BR-01` — Strict Multi-Tenant Ownership & Anti-IDOR:** Every query and mutation on `/accounts`, `/transactions`, `/transactions/pending/*`, `/transactions/{id}/items`, `/fixed_transactions`, and `/categories/*` filters strictly by the authenticated user's integer `user_id` (enforced by physical `FOREIGN KEY` constraints referencing `users.id` `ON DELETE CASCADE` across all user-owned tables). Accessing or mutating another user's resource ID must return `404 Not Found` so resource existence is never disclosed.
- **`BR-02` — Brazilian Real (`BRL`) Monetary Parsing (`parseBrlAmount`):** Monetary inputs accept localized Brazilian format (`1.200,50`, `R$ 1.200,50`) as well as dot-decimal format (`1200.50`) and reject malformed or ambiguous separators (`1.20,50`, `1.2.3`, non-numeric strings, `NaN`, `Infinity`). Expense amounts must be strictly positive (`> 0`); account balances allow zero and negative values.
- **`BR-03` — Half-Open Monthly Date Window:** Monthly variable transaction queries evaluate the half-open interval `[YYYY-MM-01 00:00:00, next_month 00:00:00)` so timestamps on the last day of the month are never dropped and behavior is identical across PostgreSQL and SQLite. `month` must be an integer in `1..12` (`422` otherwise).
- **`BR-04` — Normalized Case-Insensitive Email Identity:** User emails are trimmed and normalized to lowercase on registration, credential lookup, and JWT `sub` claims, preventing duplicate accounts that differ only by letter case.
- **`BR-05` — Backward-Compatible Auth & Payload Contracts:** To preserve seamless compatibility across legacy sessions while remaining OpenAPI 3 compliant, the backend declares `Authorization` using FastAPI's `APIKeyHeader` security scheme (enabling Swagger UI **Authorize**), accepts both raw `Authorization: <token>` and `Authorization: Bearer <token>`, verifies both `$2b$` (Python) and `$2a$` (legacy Rails) `bcrypt` digests, decodes both standard `{ "sub": "..." }` JWTs and legacy string-payload JWTs, and accepts both wrapped (`{ auth }`, `{ user }`, `{ account }`, `{ transactions }`) and flat JSON payloads *(scheduled for standardization in `#53`)*.

---

## 4. Non-Functional Requirements & Quality Gates (`NFR-*`)

### 4.1 Security & Privacy (`NFR-SEC`)

| ID | Requirement | Specification |
| :--- | :--- | :--- |
| `NFR-SEC-01` | **Password & JWT Cryptography** | Passwords are stored exclusively as salted `bcrypt` hashes. Session tokens are signed with `HS256` using `JWT_KEY` and carry an `exp` claim (default `JWT_EXPIRATION_DAYS=30`). |
| `NFR-SEC-02` | **API Rate Limiting & Route Kill-Switch** | `RateLimitMiddleware` runs outer to `CORSMiddleware` (preserving CORS headers on `429 Too Many Requests` responses with `Retry-After`). Defaults per `60s` sliding window: `10` IP-scoped requests on `POST /auth/login`, `5` IP-scoped requests on `POST /users` (resolved via the last `X-Forwarded-For` entry on Heroku), and `120` user/IP-scoped general requests. Per-route overrides and instant `0`-limit route kill-switches are configurable via `RATE_LIMIT_ROUTE_LIMITS` without code changes (`GET /up` and `OPTIONS` preflights are exempt). |
| `NFR-SEC-03` | **Production API Surface Hardening** | CORS is restricted to configured `CORS_ORIGINS` (disabling `allow_credentials` if wildcard `*` is used), and interactive OpenAPI endpoints (`/docs`, `/redoc`, `/openapi.json`) can be disabled in production via `ENABLE_DOCS=false`. |
| `NFR-SEC-04` | **Frontend HTTP Security Headers** | `frontend/vercel.json` serves enforced `Content-Security-Policy` (restricting scripts to `'self'`, styles/fonts to `'self'` + Google Fonts, connections to `'self'` + the Finrott API origin, `frame-ancestors 'none'`, `object-src 'none'`), `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: strict-origin-when-cross-origin`, and `Permissions-Policy`. |
| `NFR-SEC-05` | **Client Storage & Cache Isolation** | Financial cache keys in `localStorage` use deterministic FNV-1a hashes of the JWT subject/token so neither raw emails nor raw JWTs appear in key names, and one user never flashes another user's cached numbers. Namespaced and legacy cache keys are purged on login, signup, cross-user token refresh, logout, and `401`. Corrupted `localStorage` tokens are evicted gracefully without crashing any page. |
| `NFR-SEC-06` | **Zero Production Console Leakage** | Production code under `frontend/src/` contains zero `console.log` or `console.error` calls so tokens, headers, and financial payloads are never printed to browser DevTools. |
| `NFR-SEC-07` | **Dependency Vulnerability Gate** | Continuous Integration enforces `npm audit --audit-level=high` on every pull request and push to `main`. |

### 4.2 UX, Mobile Ergonomics & Resilience (`NFR-UX`)

| ID | Requirement | Specification |
| :--- | :--- | :--- |
| `NFR-UX-01` | **Zero Horizontal Overflow** | Every screen and modal must render with `documentElement.scrollWidth <= window.innerWidth` across mobile and desktop reference viewports (`375x812`, `414x896`, and `1280x800`). |
| `NFR-UX-02` | **iOS Safari Anti-Zoom & Input Parity** | All visible `<input>`, `<select>`, and `<textarea>` controls must resolve to a computed `font-size >= 16px` to prevent automatic iOS Safari viewport zoom on focus, and `<input type="date">` fields must match sibling input widths within `<= 1px`. |
| `NFR-UX-03` | **Theme Token Consistency** | Colors, pixel borders, hard-offset shadows, and pixel font stacks are centralized as CSS custom properties in `frontend/src/globalStyles.js`. |
| `NFR-UX-04` | **Render Crash Containment** | A root `ErrorBoundary` wraps the application shell, catching unexpected render exceptions and presenting a themed recovery screen with one-click page reload. |

### 4.3 Automated Testing & CI Gates (`NFR-QA`)

| ID | Requirement | Specification |
| :--- | :--- | :--- |
| `NFR-QA-01` | **Backend Test & Coverage Gate** | Offline `pytest` suite backed by isolated in-memory SQLite fixtures must pass with **`>= 85%`** total coverage (`--cov-fail-under=85`). |
| `NFR-QA-02` | **Frontend Unit Test, Coverage & Build Gate** | Offline `vitest` + React Testing Library suite must pass with **`>= 80%`** line and statement coverage thresholds (`vite.config.js`), followed by a clean production `vite build`. |
| `NFR-QA-03` | **Cross-Browser E2E & Visual Regression Gate** | Playwright E2E suite runs against the production preview bundle on both **`mobile-webkit`** (iPhone XR profile) and **`desktop-chromium`** (`1280x800`), enforcing core user journeys, layout assertions (`NFR-UX-01`, `NFR-UX-02`), and visual snapshots (`maxDiffPixelRatio <= 0.02`). |

---

## 5. Planned Product Roadmap & Non-Goals

> **Important:** Capabilities listed in Section 5.1 are **not yet live in the baseline**. When a roadmap item is delivered, its requirements should be promoted into Sections 2–4 in the same pull request.

### 5.1 Planned Product Capabilities (`Status: Planned`)

1. **Complete Banking Module & Atomic Balance Sync** — [Issue #48](https://github.com/Rottschaefer/Finrott/issues/48)
   - Seed a read-only catalog of major Brazilian financial institutions via `GET /banks` and remove public write/delete endpoints on `/banks`.
   - Expose full account editing and deletion directly on `AccountsPage` / `AccountCard` and populate `AddAccountPopUp` from `GET /banks`.
   - Allow linking variable transactions to an optional `account_id`, atomically adjusting the linked account's balance on transaction create, update, and delete.
2. **Month-Scoped Historical Validity for Fixed Expenses** — [Issue #51](https://github.com/Rottschaefer/Finrott/issues/51)
   - Introduce effective start/end month bounds on recurring fixed expenses so adding, repricing, or canceling a fixed bill starting in month `M` never retroactively alters historical totals in months `< M`.
   - Allow users editing or deleting a fixed expense to choose whether the change applies to the selected month, from that month onward, or to all occurrences.
3. **Pluggy Open Finance Automated Sync** — [Issue #49](https://github.com/Rottschaefer/Finrott/issues/49)
   - *Delivered (`FR-ACC-03`, `FR-ACC-05`, `FR-EXP-06`, `FR-EXP-07`):* feature-flagged backend `BANK` balance & `CREDIT` open bill sync (`credit_cards` table, migration `0003`, [Issue #81](https://github.com/Rottschaefer/Finrott/issues/81)) via lifespan-managed `PluggyClient`, transparent `GET /accounts` TTL auto-sync, `POST /accounts/sync`, `GET/POST/DELETE /accounts/connections`, Option A stacked `AccountCard` UI with `credit_only` support, display name/color overrides + reset + delete for synced/manual/`credit_only` cards (migration `0004`, [Issue #84](https://github.com/Rottschaefer/Finrott/issues/84)), and Pluggy pending transactions staging/inbox (`GET /v2/transactions`) with unified Pluggy + manual `transaction_items` bundles (migration `0006`, [ADR-0003](./docs/adr/0003-pluggy-transaction-staging-and-bundles.md)).
   - *Remaining planned scope:* frontend `connect-token` + `<PluggyConnect />` widget flow, auto-categorization rules, and investment balances/positions ([Issue #85](https://github.com/Rottschaefer/Finrott/issues/85)).
4. **Monthly Category Spending Budgets & Alerts** — *Planned Product Epic*
   - Allow users to define monthly spending ceilings (*tetos/metas de gastos*) per expense category (and an optional overall monthly ceiling).
   - Display visual budget consumption progress on category cards and trigger clear threshold warnings when spending approaches (e.g., `>= 80%`) or exceeds (`> 100%`) the defined monthly budget.

#### Related Planned Technical & Performance Track
- **Frontend bundle & request optimization** ([Issue #62](https://github.com/Rottschaefer/Finrott/issues/62)): eliminate duplicate Split View category fetches, add route-level `React.lazy` code splitting, consolidate icon packs, and prune unused assets/dependencies.
- **Standardized REST & `Bearer` Auth contracts** ([Issue #53](https://github.com/Rottschaefer/Finrott/issues/53)): centralize Axios client configuration (`Authorization: Bearer <token>`), flatten legacy Rails payload wrappers, and remove React DOM transient prop warnings.
- **Architecture evaluations** ([Issue #64](https://github.com/Rottschaefer/Finrott/issues/64), [Issue #69](https://github.com/Rottschaefer/Finrott/issues/69)): benchmark `styled-components` v5 vs. Tailwind CSS v4 and evaluate Redis-backed `O(1)` distributed rate limiting when multi-dyno scale warrants it.

### 5.2 Explicit Non-Goals (Out of Scope)

To keep Finrott focused, fast, and maintainable, the following capabilities are **explicitly out of scope**:
- **Multi-user shared ledgers or household roles:** Accounts and transactions are strictly single-owner; collaborative workspaces, permissions, and shared budgets are not planned.
- **Credit card billing engines & installment amortization (*parcelamentos*):** Statement closing/due-date rules, revolving interest calculations, and multi-installment schedule generators are outside the current product scope *(read-only open bill balance mirroring from Open Finance is supported under `FR-ACC-05`)*.
- **Income, payroll, tax, or investment portfolio accounting:** Finrott focuses on expense tracking, category budgets, and bank account balances rather than double-entry bookkeeping, variable-income asset pricing, or tax reporting.
- **Multi-currency conversion & FX feeds:** All UI summaries, budgets, and aggregations operate in Brazilian Reais (`BRL`).
- **Payment initiation or money movement:** Even with future Open Finance synchronization (`#49`), Finrott is strictly **read-and-track only** and never initiates PIX transfers, bill payments, or account debits.

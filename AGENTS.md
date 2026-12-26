# Finrott — Agent Engineering & Security Guidelines

These guidelines apply to every task in this repository. Keep changes minimal, tested, and aligned with [REQUIREMENTS.md](./REQUIREMENTS.md) and [docs/adr/](./docs/adr/).

## 1. Mandatory Security & Validation Invariants

- **Never trust external input or upstream API responses:**
  - Validate user-supplied identifiers (e.g. `pluggy_item_id`) with strict allowlist regexes (`^[A-Za-z0-9_-]{1,128}$`) in Pydantic schemas **and** defense-in-depth inside HTTP clients using URL encoding (`urllib.parse.quote(..., safe="")`).
  - Bound all external pagination loops with an explicit page cap (e.g. `MAX_ACCOUNT_PAGES`) and safely parse `totalPages`.
  - Parse third-party payloads defensively: skip malformed records missing required keys (`id`), parse optional numbers safely instead of raw `float(...)` so upstream glitches do not raise `500` or bypass fallbacks, and extract date-only values (`YYYY-MM-DD`) without timezone shifts.
- **Prevent CSS / DOM injection:**
  - Validate color fields (`primary_color`) as strict 3- or 6-digit hex strings (`^(?:[0-9A-Fa-f]{3}|[0-9A-Fa-f]{6})$`) on both backend inputs/sync and frontend `styled-components` before interpolating into CSS.
- **Strict Multi-Tenant Ownership (Anti-IDOR):**
  - Filter every database read, update, sync prune, and delete strictly by the authenticated user's integer `user_id` (all user-owned tables enforce `user_id INTEGER NOT NULL` with a physical `FOREIGN KEY` to `users.id` `ON DELETE CASCADE`).
  - Return `404 Not Found` for foreign resource IDs so existence is never disclosed.
  - Before enabling manual Open Finance connections for multiple users, require ownership-verified widget onboarding (`<PluggyConnect />`) instead of manual `itemId` entry.
- **Zero Secret & Console Leakage:**
  - Never read, print, or commit `.env` files or secrets (`JWT_KEY`, Pluggy credentials, API keys).
  - Keep production code under `frontend/src/` free of `console.log` and `console.error` (`NFR-SEC-06`).
- **FastAPI Auth & Feature Flags:**
  - Declare `Authorization` via `Security(APIKeyHeader(name="Authorization", auto_error=False))` (never raw `Header(alias="Authorization")`) to preserve OpenAPI 3 / Swagger UI compatibility.
  - Gate rollout features at the edge with normalized `user_feature_flags` (`FeatureFlag` enum in `backend/app/feature_flags.py`).

## 2. Database & Migration Rules

- Keep cash assets (`accounts`) and liabilities (`credit_cards`) in separate tables; never mix credit card debt into `accounts.balance`.
- Write all Alembic migrations idempotently in both `upgrade()` and `downgrade()` by inspecting existing tables, columns, and indexes first (tests run migrations against partial SQLite schemas as well as Postgres).
- Regenerate [docs/database.md](./docs/database.md) whenever `backend/app/models.py` or Alembic migrations change (`cd backend && uv run python scripts/generate_db_schema_doc.py`). Drift is verified automatically by `backend/tests/test_db_schema_doc.py` and `--check`.
- Prefer lifespan-managed clients on `app.state` (e.g. `app.state.pluggy_client`) over module-level mutable caches.

## 3. Development Workflow & Quality Gates

- Follow **TDD (Red → Green → Refactor)** for new features, edge cases, and security fixes.
- **Figma-first for frontend / visual changes:** Before implementing UI changes in code, design or update the affected components and screens in [Finrott — Design Base](https://www.figma.com/design/f9y7tag1n1bZ1g4wQlyh3C/Finrott-%E2%80%94-Design-Base) and get user review (unless the user explicitly approves doing design and implementation in the same turn).
- **Backend gate (`>= 85%` coverage + schema doc drift check):**
  `cd backend && uv run pytest -v --cov=app --cov-fail-under=85 && uv run python scripts/generate_db_schema_doc.py --check`
  *(If local `.env` overrides `CORS_ORIGINS`, pass `CORS_ORIGINS="http://localhost:3000,http://127.0.0.1:3000,https://finrott.vercel.app"`.)*
- **Frontend gate (`>= 80%` statements/lines + audit + build):**
  `cd frontend && npm audit --audit-level=high && npm run test:coverage && npm run build`
- **E2E / Visual gate:** run `npx playwright test` for UI changes affecting existing views (zero horizontal overflow at `375px`/`414px`/`1280px`, `>= 16px` input font size, snapshot diff `<= 0.02`).
- Update [REQUIREMENTS.md](./REQUIREMENTS.md) (and [docs/adr/](./docs/adr/) for architectural decisions) in the same PR as behavioral changes.

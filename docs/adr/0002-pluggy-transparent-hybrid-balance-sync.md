# 0002: Transparent Hybrid Pluggy Bank Balance Synchronization (Phase 1)

- **Status:** Accepted
- **Date:** 2026-12-17

## Context

Finrott users currently maintain bank account balances manually via `/accounts`. To validate Open Finance integration using **Meu Pluggy / Passport** (Pluggy's free personal-use pathway supporting up to 5 connections of the same account holder with ~24h automatic upstream refresh) while keeping the codebase ready for future multi-user expansion (`#49`), we need an initial balance-sync architecture that:

- Requires zero frontend UI changes in Phase 1;
- Avoids hitting the Pluggy API on every page reload while keeping balances fresh;
- Never breaks `/accounts` if Pluggy is slow or temporarily unavailable;
- Keeps Pluggy credentials strictly on the server; and
- Separates checking/savings cash balances (`BANK`) from credit card current bills (`CREDIT`), whose Pluggy `balance` represents debt owed rather than available funds.

Note on Pluggy commercial pricing: Pluggy's commercial Data plan starts at R\$ 2,500/month minimum (even for a handful of external users), whereas Meu Pluggy / Passport is free for personal use (up to 5 active connections for the same owner). Keeping the multi-user data model behind ADR-0001's `pluggy_sync` feature flag lets us test personally now without commercial commitment while preserving a clean upgrade path.

## Decision

Adopt a **transparent hybrid sync** architecture for Phase 1:

1. **Application-level credentials in environment variables & lifespan-managed client:** `PLUGGY_CLIENT_ID` and `PLUGGY_CLIENT_SECRET` live in backend env vars (not in a per-user database table), matching Pluggy's standard application model and avoiding storing encrypted user API secrets in Postgres. Leaving them blank safely disables outbound Pluggy calls. A single `PluggyClient` instance is created in FastAPI's `lifespan` on `app.state.pluggy_client` (zero module-level global cache), holds instance-scoped `apiKey` cache state (`self._api_key`, `self._api_key_expires_at`, `self._lock`, 1h45m TTL with single `401` retry), and owns a pooled `httpx.Client` closed cleanly on shutdown.
2. **User-scoped connections (`pluggy_items`) & edge endpoints:** Each connected bank (`itemId`) is stored in `pluggy_items` per `user_id` and managed through flag-protected endpoints (`GET/POST/DELETE /accounts/connections` and `POST /accounts/sync`).
3. **Transparent TTL auto-sync on `GET /accounts` with graceful fallback:** `GET /accounts` triggers `sync_user_accounts_if_needed`, which only calls Pluggy when the user's `pluggy_sync` flag is enabled and at least one `PluggyItem` is stale (`last_synced_at` older than `PLUGGY_SYNC_TTL_SECONDS`, default 3600s). Calls use a short timeout (`PLUGGY_TIMEOUT_SECONDS`, default 8s); on upstream errors/timeouts, the error is recorded on `pluggy_items` and `GET /accounts` returns the last persisted balances from PostgreSQL (`200 OK`).
4. **Faithful mirror upsert on `accounts`:** Synced accounts are matched by `(user_id, pluggy_account_id)` and overwrite `bank_name`, `balance`, `bank_id` (via `banks` with `primary_color` stripped of `#` and `institution_image_url`), and `last_synced_at` on every sync. Manual accounts (`pluggy_account_id IS NULL`) remain untouched.
5. **Initial `BANK`-only scope:** Phase 1 syncs only `type=BANK` (`CHECKING_ACCOUNT`, `SAVINGS_ACCOUNT`) because `AccountCard` displays `"Saldo Disponível"`. Supporting `CREDIT` accounts (`"Fatura Atual"`) is deferred to [GitHub Issue #81](https://github.com/Rottschaefer/Finrott/issues/81).

## Alternatives Considered

- **Live Pluggy fetch on every `GET /accounts`:** Adds unnecessary latency and couples page availability to Pluggy uptime.
- **Explicit-only `POST /accounts/sync` without `GET /accounts` auto-sync:** Would require frontend UI changes (a manual sync button) before balances ever update.
- **Per-user BYOK credentials table:** Would require symmetric encryption at rest for user secrets and diverges from Pluggy's standard single-app credential model.
- **Syncing `CREDIT` accounts into `accounts` immediately:** Would display credit card debt under `"Saldo Disponível"` in the current UI.

## Consequences

- **Positive:** Completely transparent to the existing React frontend; fast repeated `GET /accounts` reads; pooled HTTP connections with explicit startup/shutdown lifecycle and zero module-level global state; resilient to upstream failures; clean separation between manual and synced accounts.
- **Negative / Trade-offs:** Synced account names and colors are overwritten on each sync until user override support lands; `CREDIT` card balances await Issue `#81`; in-memory `apiKey` cache is per-worker/dyno (acceptable for low sync volume).
- **Follow-ups:** [Issue #81](https://github.com/Rottschaefer/Finrott/issues/81) (`CREDIT` card current bills), [Issue #84](https://github.com/Rottschaefer/Finrott/issues/84) (customizable display name & card color on synced accounts), Phase 2 Pluggy transaction inbox & categorization rules, and future frontend connection management UI under `#49`.

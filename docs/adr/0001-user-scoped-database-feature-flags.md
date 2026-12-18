# 0001: User-Scoped Database Feature Flags with Edge-Only Enforcement

- **Status:** Accepted
- **Date:** 2026-12-17

## Context

Finrott is a multi-tenant personal finance application (`BR-01`) where new capabilities—starting with Pluggy Open Finance bank balance synchronization—need to be rolled out to specific users (initially the owner's personal account) without exposing unfinished or credential-gated features to every user.

At the same time, feature flags carry a well-known maintainability risk (*flag debt*): scattering `if flag_enabled` conditionals across business services makes code harder to reason about and error-prone to remove once a feature reaches general availability.

## Decision

Implement a lightweight, database-backed per-user feature flag system with strict **edge-only enforcement**:

1. **Normalized table (`user_feature_flags`):** Composite primary key `(user_id, flag_key)` with `enabled: bool`, where an absent row defaults to `False`. Adding or retiring a flag requires zero schema migrations.
2. **Central `FeatureFlag` enum (`backend/app/feature_flags.py`):** Every valid flag key lives in a single `StrEnum` (e.g., `FeatureFlag.PLUGGY_SYNC = "pluggy_sync"`), providing a single grep/deletion point when retiring a flag.
3. **Edge-only checks:**
   - Dedicated feature endpoints use a FastAPI dependency (`Depends(require_feature(FeatureFlag.PLUGGY_SYNC))`), returning `403 Forbidden` when disabled and keeping service functions free of flag conditionals.
   - Shared existing endpoints (such as `GET /accounts`) invoke at most a single edge hook (e.g., `sync_user_accounts_if_needed`) that performs an early return when the flag is off.
4. **Operational CLI (`python -m app.feature_flags`):** Enables toggling and inspecting user flags (`enable`, `disable`, `list`) by normalized email without manual SQL queries.

## Alternatives Considered

- **Environment-variable email allowlist (`PLUGGY_ALLOWED_EMAILS`):** Simpler initially (no table/migration), but requires restarting Heroku dynos on every change and does not scale cleanly across multiple beta features.
- **Wide table with one boolean column per flag:** Strongly typed per column, but forces an Alembic migration every time a feature flag is added or retired.
- **External feature-flag SaaS (e.g., LaunchDarkly, Vercel Flags):** Introduces external network latency, vendor lock-in, and extra secrets for a single-backend FastAPI service whose offline test suite (`NFR-QA-01`) must run without external dependencies.

## Consequences

- **Positive:** Per-user rollouts can be toggled live without restarts; business services stay clean of scattered conditionals; retiring a flag only requires deleting its enum member and 1–2 edge hooks.
- **Negative / Trade-offs:** Adds one indexed primary-key lookup per gated request and requires running the CLI (or SQL) to grant access until an admin UI exists.

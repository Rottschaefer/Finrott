# Finrott Database Schema

This document is the single source of truth for Finrott's relational schema. The ER diagram and constraints table below are **auto-generated** from `SQLModel.metadata` in [`backend/app/models.py`](../backend/app/models.py).

## Regenerating This Document

Whenever you change `backend/app/models.py` or add an Alembic migration, regenerate this file and verify there is no drift:

```bash
cd backend
uv run python scripts/generate_db_schema_doc.py
uv run python scripts/generate_db_schema_doc.py --check
```

Drift is also enforced automatically in the backend test suite (`backend/tests/test_db_schema_doc.py`).

---

## Entity-Relationship Diagram

> **Note:** Relationships marked `FK` in the diagram are **logical relationships enforced in the application layer**. Physical database-level `FOREIGN KEY` constraints are omitted to preserve compatibility with the legacy Rails PostgreSQL schema.

<!-- SCHEMA:START -->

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
        varchar bank_name
        float balance
        int bank_id FK
        varchar pluggy_account_id
        varchar pluggy_item_id
        varchar account_subtype
        varchar custom_name
        varchar custom_primary_color
        timestamp last_synced_at
        timestamp created_at
        timestamp updated_at
    }

    credit_cards {
        int id PK
        int user_id FK
        int bank_id FK
        varchar pluggy_account_id
        varchar pluggy_item_id
        varchar name
        float balance
        float credit_limit
        float available_credit_limit
        date balance_due_date
        date balance_close_date
        varchar custom_name
        varchar custom_primary_color
        timestamp last_synced_at
        timestamp created_at
        timestamp updated_at
    }

    pluggy_items {
        int id PK
        int user_id FK
        varchar pluggy_item_id
        int connector_id
        varchar connector_name
        timestamp last_synced_at
        varchar last_sync_status
        text last_sync_error
        timestamp created_at
        timestamp updated_at
    }

    user_feature_flags {
        int user_id PK,FK
        varchar flag_key PK
        boolean enabled
        timestamp created_at
        timestamp updated_at
    }

    transactions {
        int id PK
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
        varchar user_id FK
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
        varchar series_id
        date effective_from
        date effective_until
        timestamp created_at
        timestamp updated_at
    }

    users ||--o{ accounts : "owns"
    banks |o--o{ accounts : "styles"
    users ||--o{ credit_cards : "owns"
    banks |o--o{ credit_cards : "styles"
    users ||--o{ pluggy_items : "connects"
    users ||--o{ user_feature_flags : "configures"
    users ||--o{ transactions : "records"
    users ||--o{ fixed_transactions : "schedules"
```

### Tables & Key Constraints

| Table | Primary Key | Unique Constraints | Non-Unique Indexes | Tenant Key |
| :--- | :--- | :--- | :--- | :--- |
| `users` | `id` | `(email)` | — | — (root) |
| `banks` | `id` | — | — | — (shared) |
| `accounts` | `id` | `(user_id, pluggy_account_id)` | `pluggy_account_id`, `pluggy_item_id`, `user_id` | `int` |
| `credit_cards` | `id` | `(user_id, pluggy_account_id)` | `pluggy_account_id`, `pluggy_item_id`, `user_id` | `int` |
| `pluggy_items` | `id` | `(user_id, pluggy_item_id)` | `pluggy_item_id`, `user_id` | `int` |
| `user_feature_flags` | `(user_id, flag_key)` | — | `user_id` | `int` |
| `transactions` | `id` | — | `user_id` | `varchar` |
| `fixed_transactions` | `id` | — | `effective_from`, `effective_until`, `series_id`, `user_id` | `varchar` |

<!-- SCHEMA:END -->

---

## Domain Invariants & Schema Notes

- **Multi-Tenant Isolation (`user_id`):** Every user-owned table is filtered strictly by the authenticated user's `user_id` (see [AGENTS.md](../AGENTS.md)).
  - Newer tables (`accounts`, `credit_cards`, `pluggy_items`, `user_feature_flags`) store `user_id` as `INTEGER`.
  - Legacy Rails tables (`transactions`, `fixed_transactions`) store `user_id` as `VARCHAR`; queries compare against `str(user_id)`.
- **`accounts` vs. `credit_cards` Separation:** Cash balances live exclusively in `accounts` (`accounts.balance`), while credit card liabilities live in `credit_cards` (`balance`, `credit_limit`, `available_credit_limit`, `balance_due_date`, `balance_close_date`). Credit card debt is never folded into `accounts.balance`.
- **Account & Card Customization Overrides:** `accounts` and `credit_cards` store nullable `custom_name` and `custom_primary_color` overrides alongside the original synced fields (`bank_name`, `name`, `bank_id`). Pluggy sync updates provider fields without overwriting user customizations, and the shared `banks` catalog table is never mutated per user.
- **Open Finance Sync & Feature Flags:** `pluggy_items` tracks connected Pluggy Item IDs and sync status/errors per user, while `user_feature_flags` gates rollout features (e.g., `pluggy_sync`) using a composite primary key `(user_id, flag_key)` (see [ADR-0001](./adr/0001-user-scoped-database-feature-flags.md) and [ADR-0002](./adr/0002-pluggy-transparent-hybrid-balance-sync.md)).
- **`transactions` vs. `fixed_transactions`:**
  - `transactions` holds dated variable records queried over `[month_start, next_month_start)` intervals and grouped by `(category_id, category)`.
  - `fixed_transactions` holds recurring monthly commitments versioned across time via `series_id`, `effective_from`, and `effective_until` validity slices.
- **Shared Institution Metadata (`banks`):** Stores institution display name, `primary_color` (strict 3- or 6-digit hex), URL, and logo metadata referenced by `accounts.bank_id` and `credit_cards.bank_id`.

---

## Alembic Migrations History

All migrations live in [`backend/alembic/versions/`](../backend/alembic/versions/) and are written **idempotently** in both `upgrade()` and `downgrade()`.

| Revision | File | Down Revision | Summary |
| :--- | :--- | :--- | :--- |
| `0001_fixed_tx_validity` | `0001_add_fixed_transaction_validity.py` | `None` | Adds `series_id`, `effective_from`, and `effective_until` (plus indexes) to `fixed_transactions`. |
| `0002_pluggy_balance_sync` | `0002_add_feature_flags_and_pluggy_sync.py` | `0001_fixed_tx_validity` | Creates `user_feature_flags` and `pluggy_items`; adds Pluggy sync columns and unique/lookup indexes to `accounts`. |
| `0003_credit_cards` | `0003_add_credit_cards.py` | `0002_pluggy_balance_sync` | Creates `credit_cards` table and adds `account_subtype` to `accounts`. |
| `0004_account_customization` | `0004_add_account_customization.py` | `0003_credit_cards` | Adds nullable `custom_name` and `custom_primary_color` override columns to `accounts` and `credit_cards`. |

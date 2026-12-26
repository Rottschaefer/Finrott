# 0003: Pluggy Pending Transactions Staging & Unified Transaction Bundles

- **Status:** Accepted
- **Date:** 2026-12-26

## Context

Synchronizing raw Open Finance transactions from Pluggy directly into `transactions` creates three product and data-integrity problems:

1. **Duplicate risk with manual and fixed entries:** Users may have already recorded a recurring bill or a manual cash/card expense before the bank feed settles.
2. **Split-bill and reimbursement adjustments:** A single bank outflow (e.g., a restaurant bill paid on one card) often needs an edited expense amount when friends reimburse their share.
3. **Outing bundles:** Users frequently group multiple small charges from a single outing or trip—mixing Pluggy bank/card debits with manual off-bank cash items—into one logical expense inside a category without double-counting totals.

Additionally, Pluggy's `/transactions` v1 endpoint is deprecated (sunset `2026-12-31`), and upstream records can arrive days late with past `date` values or transition from `PENDING` to `POSTED` while keeping the same transaction `id`.

## Decision

1. **Staging/Inbox Table (`pluggy_transactions`):**
   - Persist raw upstream outflows in a dedicated `pluggy_transactions` staging table with `UNIQUE (user_id, pluggy_transaction_id)` and `review_status` in `("pending", "imported", "ignored")`, plus nullable `imported_transaction_id -> transactions.id (ON DELETE SET NULL)`.
   - Track transaction sync freshness independently from account balances via `pluggy_items.last_transactions_synced_at`.
   - Sync via `GET /v2/transactions` using cursor pagination (`after` / `next`), bounded by `MAX_TRANSACTION_PAGES = 10`.
   - On initial sync (`last_transactions_synced_at IS NULL`), request a 30-day window using `dateFrom`. On incremental syncs, request `createdAtFrom` minus a 2-day overlap so late-arriving transactions are never missed.
   - Convert UTC ISO timestamps to `America/Sao_Paulo` before extracting calendar dates so late-night purchases on the last day of a month stay in the correct billing month.
   - Upsert idempotently on `(user_id, pluggy_transaction_id)`: refresh upstream status/metadata (`PENDING` → `POSTED`, description, amount, date) without ever resetting `review_status` or `imported_transaction_id`.

2. **Phase 1 Outflow Filtering Rules:**
   - Include `DEBIT` outflows from both `BANK` (including outgoing PIX) and `CREDIT` accounts, normalizing amounts to positive BRL values (`abs(amount)`).
   - Exclude `CREDIT` inflows, `operationType == "PAGAMENTO_FATURA"`, zero/malformed amounts, and future-dated installments (`local_date > today` in `America/Sao_Paulo`).

3. **Unified Bundle Line Items (`transaction_items`):**
   - Keep `transactions` as the **single source of truth** for monthly category aggregations, `DonutChart`, and category listings (guaranteeing zero double-counting).
   - Add `transaction_items` belonging to `transactions.id (ON DELETE CASCADE)` with a nullable `pluggy_transaction_id -> pluggy_transactions.id (ON DELETE SET NULL)`.
   - Items with `pluggy_transaction_id` set originate from Pluggy; items with `pluggy_transaction_id = NULL` are manual/off-bank entries.
   - When attaching a pending or manual item to an existing standalone `Transaction` (`0` rows in `transaction_items`), first seed one manual `TransactionItem` preserving its original `(description, amount, date)` before appending the new item(s), then recalculate `transaction.amount = sum(items)`.
   - Removing the sole remaining item from a bundle is rejected (`422`) so users delete the parent transaction explicitly instead of creating zero-amount rows; removing a Pluggy-linked item from a multi-item bundle reopens it as `review_status = "pending"`.
   - Deleting a parent `Transaction` cascades `transaction_items` and marks any linked `pluggy_transactions` as `review_status = "ignored"` (`imported_transaction_id = NULL`) so deleted expenses do not haunt the inbox.

4. **UX Entry Point & Feature-Flag Boundary:**
   - Surface pending transactions via **Option A**: a gold-accent banner directly above `HeroSummaryCard` on `/expenses` (shown only when `pending_count > 0` for `pluggy_sync`-enabled users; hidden when `0` or `403`).
   - Gate all Pluggy inbox endpoints (`/transactions/pending/*`) behind `FeatureFlag.PLUGGY_SYNC`.
   - Keep manual bundle item CRUD (`/transactions/{id}/items`) available to all authenticated users so non-Pluggy users can also group sub-items.

## Alternatives Considered

- **Auto-importing Pluggy transactions directly into `transactions`:** Rejected because it pollutes monthly totals with duplicates, bill payments, and unadjusted split bills.
- **Separate `bundle_pluggy_items` and `bundle_manual_items` tables:** Rejected because unifying both sources into `transaction_items` with nullable `pluggy_transaction_id` simplifies totals, UI rendering, and promoting standalone expenses into bundles.
- **Using `dateFrom` for incremental syncs:** Rejected because late-settling transactions with past `date` values would be missed permanently.

## Consequences

- **Positive:** Zero duplicate imports, zero double-counting in category totals, accurate BRT month attribution, clean separation between raw Open Finance staging and curated user expenses, and unified manual + Open Finance bundling.
- **Negative / Trade-offs:** Adds two tables (`pluggy_transactions`, `transaction_items`), one nullable column (`pluggy_items.last_transactions_synced_at`), and explicit user review before Pluggy debits affect monthly spend.
- **Security Controls:** Every query and mutation filters strictly by authenticated integer `user_id` (`404` on foreign IDs). `account_id` is validated with strict regex allowlist + URL encoding, pagination is capped at `MAX_TRANSACTION_PAGES = 10`, and upstream payloads are parsed defensively (skipping malformed IDs, booleans, `NaN`, or `Infinity`).
- **Follow-ups:** Automated categorization rules, `<PluggyConnect />` widget onboarding, and investment positions tracking ([Issue #85](https://github.com/Rottschaefer/Finrott/issues/85)).

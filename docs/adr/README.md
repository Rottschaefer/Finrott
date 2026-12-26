# Architecture Decision Records (ADRs)

This directory documents the significant architectural decisions made for **Finrott**, along with their context, considered alternatives, and trade-offs.

## Index

| ADR | Title | Status | Date |
| :--- | :--- | :--- | :--- |
| [0001](./0001-user-scoped-database-feature-flags.md) | User-Scoped Database Feature Flags with Edge-Only Enforcement | Accepted | 2026-12-17 |
| [0002](./0002-pluggy-transparent-hybrid-balance-sync.md) | Transparent Hybrid Pluggy Bank Balance Synchronization (Phase 1) | Accepted | 2026-12-17 |
| [0003](./0003-pluggy-transaction-staging-and-bundles.md) | Pluggy Pending Transactions Staging & Unified Transaction Bundles | Accepted | 2026-12-26 |

## Status Legend

- **Proposed:** Under discussion; not yet implemented.
- **Accepted:** Approved and implemented in the codebase.
- **Deprecated:** No longer recommended for new work.
- **Superseded:** Replaced by a newer ADR (linked in the header).

## Adding a New ADR

1. Copy [`0000-template.md`](./0000-template.md) to `NNNN-short-kebab-title.md` using the next sequential 4-digit number.
2. Keep the ADR concise, factual, and written in English.
3. Add a row to the index table above in the same pull request.

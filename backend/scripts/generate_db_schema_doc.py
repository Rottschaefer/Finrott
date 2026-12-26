"""Generate deterministic database schema documentation from SQLModel metadata.

Usage (from backend/):
    uv run python scripts/generate_db_schema_doc.py           # update docs/database.md
    uv run python scripts/generate_db_schema_doc.py --check   # exit 1 if out of date
    uv run python scripts/generate_db_schema_doc.py --stdout  # print rendered section
"""

from __future__ import annotations

import argparse
from pathlib import Path
import sys

BACKEND_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = BACKEND_DIR.parent
DEFAULT_DOC_PATH = REPO_ROOT / "docs" / "database.md"

START_MARKER = "<!-- SCHEMA:START -->"
END_MARKER = "<!-- SCHEMA:END -->"

if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import (  # noqa: E402
    Boolean,
    Date,
    DateTime,
    Float,
    Index,
    Integer,
    Numeric,
    String,
    Table,
    Text,
    UniqueConstraint,
)
from sqlmodel import SQLModel  # noqa: E402

# Import models so every table is registered on SQLModel.metadata.
import app.models  # noqa: E402, F401

PREFERRED_TABLE_ORDER: tuple[str, ...] = (
    "users",
    "banks",
    "accounts",
    "credit_cards",
    "pluggy_items",
    "user_feature_flags",
    "transactions",
    "transaction_items",
    "pluggy_transactions",
    "fixed_transactions",
)

# Optional human-readable verbs for Mermaid relationship labels; falls back automatically.
RELATIONSHIP_LABELS: dict[tuple[str, str, str], str] = {
    ("users", "accounts", "user_id"): "owns",
    ("banks", "accounts", "bank_id"): "styles",
    ("users", "credit_cards", "user_id"): "owns",
    ("banks", "credit_cards", "bank_id"): "styles",
    ("users", "pluggy_items", "user_id"): "connects",
    ("users", "user_feature_flags", "user_id"): "configures",
    ("users", "transactions", "user_id"): "records",
    ("users", "transaction_items", "user_id"): "owns",
    ("transactions", "transaction_items", "transaction_id"): "contains",
    ("pluggy_transactions", "transaction_items", "pluggy_transaction_id"): "sources",
    ("users", "pluggy_transactions", "user_id"): "stages",
    ("transactions", "pluggy_transactions", "imported_transaction_id"): "imports",
    ("users", "fixed_transactions", "user_id"): "schedules",
}


def _mermaid_type(sa_type: object) -> str:
    if isinstance(sa_type, Boolean):
        return "boolean"
    if isinstance(sa_type, Integer):
        return "int"
    if isinstance(sa_type, Float):
        return "float"
    if isinstance(sa_type, Numeric):
        return "numeric"
    if isinstance(sa_type, DateTime):
        return "timestamp"
    if isinstance(sa_type, Date):
        return "date"
    if isinstance(sa_type, Text):
        return "text"
    if isinstance(sa_type, String):
        return "varchar"
    return str(sa_type).lower().split("(")[0]


def _ordered_tables() -> list[Table]:
    metadata_tables = SQLModel.metadata.tables
    ordered = [metadata_tables[name] for name in PREFERRED_TABLE_ORDER if name in metadata_tables]
    extras = sorted(name for name in metadata_tables if name not in PREFERRED_TABLE_ORDER)
    ordered.extend(metadata_tables[name] for name in extras)
    return ordered


def _single_column_uniques(table: Table) -> set[str]:
    uniques: set[str] = set()
    for column in table.columns:
        if column.unique:
            uniques.add(column.name)
    for constraint in table.constraints:
        if isinstance(constraint, UniqueConstraint) and len(constraint.columns) == 1:
            uniques.add(next(iter(constraint.columns)).name)
    for index in table.indexes:
        if isinstance(index, Index) and index.unique and len(index.columns) == 1:
            uniques.add(next(iter(index.columns)).name)
    return uniques


def _unique_descriptions(table: Table) -> list[str]:
    descriptions: set[str] = set()
    for constraint in table.constraints:
        if isinstance(constraint, UniqueConstraint):
            cols = ", ".join(col.name for col in constraint.columns)
            descriptions.add(f"`({cols})`")
    for index in table.indexes:
        if isinstance(index, Index) and index.unique:
            cols = ", ".join(col.name for col in index.columns)
            descriptions.add(f"`({cols})`")
    for column in table.columns:
        if column.unique:
            descriptions.add(f"`({column.name})`")
    return sorted(descriptions)


def _indexed_columns(table: Table) -> list[str]:
    indexed: set[str] = set()
    for index in table.indexes:
        if not index.unique:
            cols = ", ".join(col.name for col in index.columns)
            indexed.add(f"`{cols}`")
    return sorted(indexed)


def _column_keys(*, is_pk: bool, is_uk: bool, has_fk: bool) -> str:
    tags: list[str] = []
    if is_pk:
        tags.append("PK")
    if is_uk and not is_pk:
        tags.append("UK")
    if has_fk:
        tags.append("FK")
    return ",".join(tags)


def _foreign_key_descriptions(table: Table) -> list[str]:
    fks = sorted(
        table.foreign_keys,
        key=lambda fk: (fk.parent.name, fk.column.table.name, fk.column.name),
    )
    items: list[str] = []
    for fk in fks:
        ondelete = f" ({fk.ondelete})" if fk.ondelete else ""
        items.append(f"`{fk.parent.name} -> {fk.column.table.name}.{fk.column.name}{ondelete}`")
    return items


def _mermaid_relationships(tables: list[Table]) -> list[str]:
    lines: list[str] = []
    for table in tables:
        fks = sorted(
            table.foreign_keys,
            key=lambda fk: (fk.column.table.name, fk.parent.name),
        )
        for fk in fks:
            ref_table = fk.column.table.name
            cardinality = "|o--o{" if fk.parent.nullable else "||--o{"
            label = RELATIONSHIP_LABELS.get(
                (ref_table, table.name, fk.parent.name),
                f"references {fk.parent.name}",
            )
            lines.append(f'    {ref_table} {cardinality} {table.name} : "{label}"')
    return lines


def render_schema_section() -> str:
    """Render the Mermaid ER diagram and constraints table from SQLModel metadata."""
    tables = _ordered_tables()
    lines: list[str] = ["```mermaid", "erDiagram"]

    for table in tables:
        single_uniques = _single_column_uniques(table)
        lines.append(f"    {table.name} {{")
        for column in table.columns:
            col_type = _mermaid_type(column.type)
            keys = _column_keys(
                is_pk=bool(column.primary_key),
                is_uk=column.name in single_uniques,
                has_fk=bool(column.foreign_keys),
            )
            suffix = f" {keys}" if keys else ""
            lines.append(f"        {col_type} {column.name}{suffix}")
        lines.append("    }")
        lines.append("")

    for rel in _mermaid_relationships(tables):
        lines.append(rel)

    lines.append("```")
    lines.append("")
    lines.append("### Tables & Key Constraints")
    lines.append("")
    lines.append(
        "| Table | Primary Key | Foreign Keys | Unique Constraints | Non-Unique Indexes | Tenant Key |"
    )
    lines.append("| :--- | :--- | :--- | :--- | :--- | :--- |")

    for table in tables:
        pk_cols = [col.name for col in table.primary_key.columns]
        pk_text = f"`({', '.join(pk_cols)})`" if len(pk_cols) > 1 else f"`{pk_cols[0]}`"

        fk_items = _foreign_key_descriptions(table)
        fk_text = ", ".join(fk_items) if fk_items else "—"

        uniques = _unique_descriptions(table)
        uniques_text = ", ".join(uniques) if uniques else "—"

        indexes = _indexed_columns(table)
        indexes_text = ", ".join(indexes) if indexes else "—"

        if "user_id" in table.columns:
            tenant_text = f"`{_mermaid_type(table.columns['user_id'].type)}`"
        elif table.name == "users":
            tenant_text = "— (root)"
        else:
            tenant_text = "— (shared)"

        lines.append(
            f"| `{table.name}` | {pk_text} | {fk_text} | {uniques_text} | {indexes_text} | {tenant_text} |"
        )

    return "\n".join(lines)


def sync_schema_doc(doc_path: Path, *, check: bool = False) -> bool:
    """Sync the generated schema section inside doc_path between markers.

    Returns True when the file is already up to date, False when drift is detected.
    When check=False and drift is detected, writes the updated content to doc_path.
    """
    content = doc_path.read_text(encoding="utf-8")
    start_idx = content.find(START_MARKER)
    end_idx = content.find(END_MARKER)
    if start_idx == -1 or end_idx == -1 or end_idx <= start_idx:
        raise ValueError(
            f"Expected {START_MARKER} ... {END_MARKER} markers in {doc_path}"
        )

    rendered = render_schema_section()
    before = content[: start_idx + len(START_MARKER)]
    after = content[end_idx:]
    updated = f"{before}\n\n{rendered}\n\n{after}"

    is_current = updated == content
    if not is_current and not check:
        doc_path.write_text(updated, encoding="utf-8")
    return is_current


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Generate deterministic database schema documentation from SQLModel metadata."
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Verify docs/database.md matches SQLModel.metadata without modifying it.",
    )
    parser.add_argument(
        "--stdout",
        action="store_true",
        help="Print the generated schema section to stdout.",
    )
    parser.add_argument(
        "--doc",
        type=Path,
        default=DEFAULT_DOC_PATH,
        help="Target markdown file containing SCHEMA:START / SCHEMA:END markers.",
    )
    args = parser.parse_args(argv)

    if args.stdout:
        print(render_schema_section())
        return 0

    is_current = sync_schema_doc(args.doc, check=args.check)
    if args.check:
        if not is_current:
            print(
                f"{args.doc} is out of date. Run: cd backend && uv run python scripts/generate_db_schema_doc.py",
                file=sys.stderr,
            )
            return 1
        return 0

    if is_current:
        print(f"{args.doc} is already up to date.")
    else:
        print(f"Updated {args.doc}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

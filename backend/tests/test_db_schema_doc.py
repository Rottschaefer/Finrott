from pathlib import Path

from sqlmodel import SQLModel

import app.models  # noqa: F401
from scripts.generate_db_schema_doc import (
    DEFAULT_DOC_PATH,
    END_MARKER,
    START_MARKER,
    main,
    render_schema_section,
    sync_schema_doc,
)


def test_database_doc_is_up_to_date():
    assert DEFAULT_DOC_PATH.exists()
    assert main(["--check"]) == 0


def test_render_schema_section_covers_all_sqlmodel_tables():
    rendered = render_schema_section()
    assert rendered.startswith("```mermaid\nerDiagram\n")
    for table_name in SQLModel.metadata.tables:
        assert f"    {table_name} {{" in rendered
        assert f"| `{table_name}` |" in rendered
    assert "`user_id -> users.id (CASCADE)`" in rendered
    assert "`bank_id -> banks.id (SET NULL)`" in rendered


def test_sync_schema_doc_detects_and_fixes_drift(tmp_path: Path):
    doc = tmp_path / "database.md"
    doc.write_text(
        f"# Schema\n\n{START_MARKER}\nstale content\n{END_MARKER}\n",
        encoding="utf-8",
    )

    assert sync_schema_doc(doc, check=True) is False
    assert main(["--check", "--doc", str(doc)]) == 1

    assert sync_schema_doc(doc, check=False) is False
    assert sync_schema_doc(doc, check=True) is True
    assert main(["--check", "--doc", str(doc)]) == 0
    assert "stale content" not in doc.read_text(encoding="utf-8")

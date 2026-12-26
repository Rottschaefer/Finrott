from collections.abc import Generator
import os

os.environ.setdefault("JWT_KEY", "test-only-jwt-key-32-bytes-minimum-length")

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import event
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine

from app.config import settings
from app.database import get_session
from app.main import app


@pytest.fixture(name="session")
def session_fixture() -> Generator[Session, None, None]:
    """Cria um banco SQLite em memória isolado e limpo para cada teste."""
    test_engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(test_engine, "connect")
    def _enable_sqlite_foreign_keys(dbapi_connection, _connection_record) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    SQLModel.metadata.create_all(test_engine)
    with Session(test_engine) as session:
        yield session


@pytest.fixture(name="client")
def client_fixture(session: Session, monkeypatch: pytest.MonkeyPatch) -> Generator[TestClient, None, None]:
    """Injeta a sessão em memória no FastAPI sem precisar de PostgreSQL/Docker."""
    monkeypatch.setattr(settings, "AUTO_CREATE_TABLES", False)

    def get_session_override() -> Generator[Session, None, None]:
        yield session

    if hasattr(app.state, "rate_limit_store"):
        app.state.rate_limit_store.reset()

    app.dependency_overrides[get_session] = get_session_override
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    if hasattr(app.state, "rate_limit_store"):
        app.state.rate_limit_store.reset()

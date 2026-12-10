from collections.abc import Generator

from sqlmodel import Session, SQLModel, create_engine

from app.config import settings

connect_args = (
    {"check_same_thread": False}
    if settings.sqlalchemy_database_url.startswith("sqlite")
    else {}
)

engine = create_engine(
    settings.sqlalchemy_database_url,
    connect_args=connect_args,
    pool_pre_ping=True,
)


def init_db() -> None:
    """Cria as tabelas caso ainda não existam (não altera nem apaga tabelas existentes)."""
    SQLModel.metadata.create_all(engine)


def get_session() -> Generator[Session, None, None]:
    """Dependência do FastAPI que fornece uma sessão de banco por requisição."""
    with Session(engine) as session:
        yield session

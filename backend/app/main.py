from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.database import init_db
from app.routers import accounts, auth, banks, fixed_transactions, transactions, users


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncGenerator[None, None]:
    print("Initializing Finrott backend...")
    if settings.AUTO_CREATE_TABLES:
        init_db()
    yield


app = FastAPI(
    title="Finrott API",
    description="Backend FastAPI do Finrott — controle financeiro pessoal.",
    version="1.0.0",
    lifespan=lifespan,
)

allow_origins = settings.cors_origins_list
app.add_middleware(
    CORSMiddleware,
    allow_origins=allow_origins,
    allow_credentials=allow_origins != ["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(users.router)
app.include_router(accounts.router)
app.include_router(banks.router)
app.include_router(transactions.router)
app.include_router(fixed_transactions.router)


@app.get("/up", tags=["Health"])
def health_check() -> dict[str, str]:
    """Healthcheck compatível com a rota `/up` anterior do Rails."""
    return {"status": "ok"}

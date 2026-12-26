from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import Settings, settings
from app.database import init_db
from app.rate_limit import InMemoryRateLimitStore, RateLimitMiddleware, RateLimitStore
from app.routers import (
    accounts,
    auth,
    banks,
    fixed_transactions,
    pending_transactions,
    transactions,
    users,
)
from app.services.pluggy_client import PluggyClient, build_pluggy_client


def create_app(
    app_settings: Settings = settings,
    rate_limit_store: RateLimitStore | None = None,
    pluggy_client: PluggyClient | None = None,
) -> FastAPI:
    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncGenerator[None, None]:
        print("Initializing Finrott backend...")
        if app_settings.AUTO_CREATE_TABLES:
            init_db()

        managed_pluggy_client: PluggyClient | None = None
        if pluggy_client is None:
            managed_pluggy_client = build_pluggy_client(app_settings)
            _app.state.pluggy_client = managed_pluggy_client
        else:
            _app.state.pluggy_client = pluggy_client

        try:
            yield
        finally:
            if managed_pluggy_client is not None:
                managed_pluggy_client.close()
                _app.state.pluggy_client = None

    application = FastAPI(
        title="Finrott API",
        description="Backend FastAPI do Finrott — controle financeiro pessoal.",
        version="1.0.0",
        lifespan=lifespan,
        docs_url="/docs" if app_settings.ENABLE_DOCS else None,
        redoc_url="/redoc" if app_settings.ENABLE_DOCS else None,
        openapi_url="/openapi.json" if app_settings.ENABLE_DOCS else None,
    )

    store: RateLimitStore = rate_limit_store if rate_limit_store is not None else InMemoryRateLimitStore()
    application.state.rate_limit_store = store
    application.state.pluggy_client = pluggy_client

    # Registrado antes do CORSMiddleware para que respostas 429 preservem headers CORS
    application.add_middleware(
        RateLimitMiddleware,
        store=store,
        app_settings=app_settings,
    )

    allow_origins = app_settings.cors_origins_list
    application.add_middleware(
        CORSMiddleware,
        allow_origins=allow_origins,
        allow_credentials=allow_origins != ["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    application.include_router(auth.router)
    application.include_router(users.router)
    application.include_router(accounts.router)
    application.include_router(banks.router)
    # Registrado antes de transactions.router para que /transactions/pending/* tenha precedência sobre /{transaction_id}
    application.include_router(pending_transactions.router)
    application.include_router(transactions.router)
    application.include_router(fixed_transactions.router)

    @application.get("/up", tags=["Health"])
    def health_check() -> dict[str, str]:
        """Healthcheck compatível com a rota `/up` anterior do Rails."""
        return {"status": "ok"}

    return application


app = create_app(settings)

import json

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def normalize_route_path(path: str) -> str:
    """Normaliza o caminho da rota removendo barras finais extras (exceto '/')."""
    cleaned = path.strip().rstrip("/")
    return cleaned or "/"


def normalize_route_key(raw_key: str) -> str:
    """Normaliza chaves de rate limit no formato 'METHOD /rota' ou '/rota'."""
    parts = raw_key.strip().split()
    if len(parts) == 1:
        path = parts[0]
        if not path.startswith("/"):
            raise ValueError(f"Invalid route path in rate limit map: {raw_key!r}")
        return normalize_route_path(path)

    if len(parts) == 2:
        method, path = parts
        if not method.isalpha() or not path.startswith("/"):
            raise ValueError(f"Invalid route rate-limit key: {raw_key!r}")
        return f"{method.upper()} {normalize_route_path(path)}"

    raise ValueError(f"Invalid route rate-limit key: {raw_key!r}")


def parse_route_rate_limits(raw: str | dict[str, int]) -> dict[str, int]:
    """Faz parse e validação do mapa JSON de limites por rota."""
    if isinstance(raw, str):
        if not raw.strip():
            return {}
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise ValueError(f"RATE_LIMIT_ROUTE_LIMITS must be valid JSON: {exc.msg}") from exc
        if not isinstance(parsed, dict):
            raise ValueError("RATE_LIMIT_ROUTE_LIMITS must be a JSON object mapping routes to integer limits")
    elif isinstance(raw, dict):
        parsed = raw
    else:
        raise ValueError("RATE_LIMIT_ROUTE_LIMITS must be a JSON string or mapping")

    normalized: dict[str, int] = {}
    for key, value in parsed.items():
        if not isinstance(key, str):
            raise ValueError("Route rate-limit keys must be strings")
        if not isinstance(value, int) or isinstance(value, bool) or value < 0:
            raise ValueError(f"Rate limit for {key!r} must be an integer >= 0")
        normalized[normalize_route_key(key)] = value

    return normalized


class Settings(BaseSettings):
    """Configurações carregadas de variáveis de ambiente ou arquivo .env."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    DATABASE_URL: str = "postgresql+psycopg://finrott:finrott@localhost:5432/finrott_dev"
    JWT_KEY: str = Field(..., min_length=1)
    JWT_EXPIRATION_DAYS: int = 30
    CORS_ORIGINS: str = "http://localhost:3000,http://127.0.0.1:3000,https://finrott.vercel.app"
    AUTO_CREATE_TABLES: bool = True
    ENABLE_DOCS: bool = True
    RATE_LIMIT_ENABLED: bool = True
    RATE_LIMIT_WINDOW_SECONDS: int = Field(default=60, ge=1)
    RATE_LIMIT_LOGIN_MAX_REQUESTS: int = Field(default=10, ge=0)
    RATE_LIMIT_SIGNUP_MAX_REQUESTS: int = Field(default=5, ge=0)
    RATE_LIMIT_GENERAL_MAX_REQUESTS: int = Field(default=120, ge=0)
    RATE_LIMIT_ROUTE_LIMITS: str = ""
    PLUGGY_CLIENT_ID: str = ""
    PLUGGY_CLIENT_SECRET: str = ""
    PLUGGY_API_BASE_URL: str = "https://api.pluggy.ai"
    PLUGGY_SYNC_TTL_SECONDS: int = Field(default=3600, ge=0)
    PLUGGY_TIMEOUT_SECONDS: float = Field(default=8.0, gt=0)

    @field_validator("RATE_LIMIT_ROUTE_LIMITS")
    @classmethod
    def _validate_route_rate_limits(cls, value: str) -> str:
        parse_route_rate_limits(value)
        return value

    @property
    def route_rate_limits_map(self) -> dict[str, int]:
        """Retorna o hash map unificado de limites por rota (sobrescrevível por env var)."""
        limits: dict[str, int] = {
            "POST /auth/login": self.RATE_LIMIT_LOGIN_MAX_REQUESTS,
            "POST /users": self.RATE_LIMIT_SIGNUP_MAX_REQUESTS,
        }
        limits.update(parse_route_rate_limits(self.RATE_LIMIT_ROUTE_LIMITS))
        return limits

    @property
    def sqlalchemy_database_url(self) -> str:
        """Normaliza URLs postgres:// ou postgresql:// (padrão Heroku) para psycopg v3."""
        url = self.DATABASE_URL.strip()
        if url.startswith("postgres://"):
            return url.replace("postgres://", "postgresql+psycopg://", 1)
        if url.startswith("postgresql://"):
            return url.replace("postgresql://", "postgresql+psycopg://", 1)
        return url

    @property
    def cors_origins_list(self) -> list[str]:
        if self.CORS_ORIGINS.strip() == "*":
            return ["*"]
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]

    @property
    def pluggy_configured(self) -> bool:
        """Indica se as credenciais da Pluggy estão configuradas no ambiente."""
        return bool(self.PLUGGY_CLIENT_ID.strip() and self.PLUGGY_CLIENT_SECRET.strip())


settings = Settings()

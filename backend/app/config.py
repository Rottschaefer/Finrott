from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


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
    RATE_LIMIT_LOGIN_MAX_REQUESTS: int = Field(default=10, ge=1)
    RATE_LIMIT_SIGNUP_MAX_REQUESTS: int = Field(default=5, ge=1)
    RATE_LIMIT_GENERAL_MAX_REQUESTS: int = Field(default=120, ge=1)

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


settings = Settings()

from functools import lru_cache

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: str = "development"
    database_url: str = "postgresql+psycopg://bbps:bbps@localhost:5432/bbps"

    session_cookie_name: str = "bbps_session"
    session_ttl_minutes: int = 480
    cookie_secure: bool = False
    max_failed_logins: int = 5
    lockout_minutes: int = 15
    cors_origins: list[str] = ["http://localhost:3000"]

    # Development seed only. The seed command refuses to run in production.
    seed_admin_password: str = "Admin-Dev-Pass-123!"  # noqa: S105 - dev-only default

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    @model_validator(mode="after")
    def _production_guards(self) -> "Settings":
        if self.is_production and not self.cookie_secure:
            raise ValueError("COOKIE_SECURE must be true when APP_ENV=production")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()

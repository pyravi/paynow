from functools import lru_cache
from typing import Literal

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEV_SECRET = "dev-only-secret-key-change-me-0123456789abcdef"  # noqa: S105 - dev-only default


class Settings(BaseSettings):
    """All behaviour switches live here and can be set in `.env` (see `.env.example`)."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: str = "development"
    database_url: str = "postgresql+psycopg://bbps:bbps@localhost:5432/bbps"
    # Root secret used to derive OTP HMAC and KYC PAN encryption keys.
    # Production must set a long random value (later: AWS Secrets Manager / KMS).
    app_secret_key: str = DEV_SECRET

    session_cookie_name: str = "bbps_session"
    session_ttl_minutes: int = 480
    cookie_secure: bool = False
    max_failed_logins: int = 5
    lockout_minutes: int = 15
    cors_origins: list[str] = ["http://localhost:3000"]

    # --- Mobile OTP sign-in for merchant users ---------------------------------------------
    otp_login_enabled: bool = True
    otp_length: int = 6
    otp_ttl_seconds: int = 300
    otp_max_attempts: int = 5
    otp_resend_cooldown_seconds: int = 30
    otp_max_sends_per_hour: int = 5
    otp_max_sends_per_ip_hour: int = 30
    # Development helper: return the OTP in the API response so it can be tested without SMS.
    # Refused in production.
    otp_dev_echo: bool = False
    # Provider-neutral SMS sender. "console" sends nothing (and never logs the code).
    sms_provider: Literal["console"] = "console"

    # --- Captcha on password login and OTP request ------------------------------------------
    # none = disabled; mock = dev only (token must be "dev-pass"); others verify with the provider.
    captcha_provider: Literal["none", "mock", "turnstile", "hcaptcha", "recaptcha"] = "mock"
    captcha_site_key: str = ""
    captcha_secret_key: str = ""

    # Development seed only. The seed command refuses to run in production.
    seed_admin_password: str = "Admin-Dev-Pass-123!"  # noqa: S105 - dev-only default

    # KYC evidence is local-only in development and must use private S3 storage in production.
    evidence_storage_backend: Literal["local", "s3"] = "local"
    evidence_storage_dir: str = ".data/evidence"
    evidence_s3_bucket: str = ""
    evidence_s3_endpoint_url: str = ""
    aws_region: str = "ap-south-1"

    # Only the local mock adapter exists until an authorised BBPS provider is selected.
    bbps_provider: Literal["mock", "disabled"] = "mock"

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    @model_validator(mode="after")
    def _production_guards(self) -> "Settings":
        if not self.is_production:
            return self
        problems: list[str] = []
        if not self.cookie_secure:
            problems.append("COOKIE_SECURE must be true")
        if self.app_secret_key == DEV_SECRET or len(self.app_secret_key) < 32:
            problems.append("APP_SECRET_KEY must be a random value of at least 32 characters")
        if self.otp_dev_echo:
            problems.append("OTP_DEV_ECHO must be false")
        if self.otp_login_enabled and self.sms_provider == "console":
            problems.append("OTP_LOGIN_ENABLED needs a real SMS provider (none is wired yet); set it to false")
        if self.captcha_provider == "mock":
            problems.append("CAPTCHA_PROVIDER=mock is not allowed")
        if self.captcha_provider in {"turnstile", "hcaptcha", "recaptcha"} and not (
            self.captcha_site_key and self.captcha_secret_key
        ):
            problems.append("CAPTCHA_SITE_KEY and CAPTCHA_SECRET_KEY are required for the chosen captcha provider")
        if self.evidence_storage_backend != "s3" or not self.evidence_s3_bucket:
            problems.append(
                "Production KYC evidence storage requires EVIDENCE_STORAGE_BACKEND=s3 and EVIDENCE_S3_BUCKET"
            )
        if self.bbps_provider == "mock":
            problems.append("BBPS_PROVIDER=mock is not allowed in production; select a verified provider")
        if problems:
            raise ValueError("Unsafe production configuration: " + "; ".join(problems))
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()

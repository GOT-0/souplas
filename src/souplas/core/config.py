from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import AnyHttpUrl, EmailStr, Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
        hide_input_in_errors=True,
    )

    app_name: str = "SouPlas API"
    app_env: Literal["development", "test", "production"] = "development"
    app_debug: bool = False
    api_v1_prefix: str = "/api/v1"
    database_url: SecretStr
    cors_origins: list[AnyHttpUrl] = []
    auth_encryption_key: SecretStr | None = None
    auth_access_minutes: int = Field(default=15, ge=1, le=60)
    auth_refresh_days: int = Field(default=14, ge=1, le=30)
    smtp_host: str | None = None
    smtp_port: int = Field(default=587, ge=1, le=65535)
    smtp_security: Literal["starttls", "tls", "none"] = "starttls"
    smtp_timeout_seconds: float = Field(default=20, ge=1, le=30)
    mail_max_attempts: int = Field(default=5, ge=1, le=10)
    mail_retry_seconds: int = Field(default=60, ge=1, le=3600)
    auth_public_base_url: AnyHttpUrl = AnyHttpUrl("http://localhost:3000")
    smtp_username: str | None = None
    smtp_password: SecretStr | None = None
    smtp_from: EmailStr | None = None
    media_storage_path: Path = Path("var/media")
    media_max_bytes: int = Field(default=10485760, ge=1024, le=52428800)
    media_max_pixels: int = Field(default=20000000, ge=1, le=40000000)
    comments_write_limit: int = Field(default=10, ge=1, le=100)
    comments_limit_seconds: int = Field(default=300, ge=60, le=3600)
    newsletter_public_base_url: AnyHttpUrl = AnyHttpUrl("http://127.0.0.1:8000")
    newsletter_confirmation_hours: int = Field(default=24, ge=1, le=72)
    newsletter_max_recipients: int = Field(default=10000, ge=1, le=100000)
    analytics_receipt_minutes: int = Field(default=15, ge=1, le=60)

    @model_validator(mode="after")
    def smtp_transport(self) -> "Settings":
        if self.smtp_security == "none" and (
            self.app_env == "production" or self.smtp_username or self.smtp_password
        ):
            raise ValueError("SMTP sans TLS est reserve aux captures locales sans identifiants.")
        if self.smtp_security == "none" and self.smtp_host not in (
            None, "localhost", "127.0.0.1", "::1", "mailpit"
        ):
            raise ValueError("SMTP sans TLS doit cibler une capture locale.")
        if bool(self.smtp_username) != bool(self.smtp_password):
            raise ValueError("Configurer ensemble SMTP_USERNAME et SMTP_PASSWORD.")
        return self

    @field_validator("newsletter_public_base_url", "auth_public_base_url")
    @classmethod
    def newsletter_origin(cls, value: AnyHttpUrl) -> AnyHttpUrl:
        if (
            value.username
            or value.password
            or value.query
            or value.fragment
            or value.path not in (None, "/")
        ):
            raise ValueError(
                "Utiliser une origine HTTP(S) sans identifiants, chemin, requete ni fragment."
            )
        return value

    @field_validator(
        "smtp_host",
        "smtp_from",
        "smtp_username",
        "smtp_password",
        "auth_encryption_key",
        mode="before",
    )
    @classmethod
    def empty_optional_setting(cls, value: object) -> object:
        return None if value == "" else value


@lru_cache
def get_settings() -> Settings:
    return Settings()

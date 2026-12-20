from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL

PROJECT_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env", env_file_encoding="utf-8", extra="ignore",
        hide_input_in_errors=True,
    )

    app_env: Literal["development", "test", "production"] = "development"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    database_url: SecretStr
    cors_origins: list[str] = Field(
        default_factory=lambda: ["http://localhost:5173", "http://127.0.0.1:5173"]
    )
    jwt_secret: SecretStr | None = None
    jwt_secret_file: Path = PROJECT_ROOT / ".secrets" / "jwt.key"
    access_token_minutes: int = Field(default=10, ge=1, le=60)
    refresh_session_hours: int = Field(default=12, ge=1, le=168)
    media_root: Path = PROJECT_ROOT / "backend" / "storage" / "products"
    import_max_bytes: int = Field(default=5 * 1024 * 1024, ge=1024, le=5 * 1024 * 1024)
    import_max_rows: int = Field(default=10000, ge=1, le=20000)
    import_expiry_minutes: int = Field(default=60, ge=5, le=1440)
    document_root: Path = PROJECT_ROOT / "backend" / "storage" / "documents"
    document_max_bytes: int = Field(default=5 * 1024 * 1024, ge=1024, le=5 * 1024 * 1024)
    document_max_pixels: int = Field(default=18_000_000, ge=100_000, le=30_000_000)
    document_max_pages: int = Field(default=12, ge=1, le=30)
    document_max_attempts: int = Field(default=3, ge=1, le=10)
    document_timeout_seconds: int = Field(default=150, ge=1, le=600)
    document_ocr_timeout_seconds: int = Field(default=40, ge=1, le=120)
    document_probe_timeout_seconds: int = Field(default=5, ge=1, le=10)
    document_tesseract: str = "tesseract"
    documents_mode: Literal["disabled", "enabled", "paused"] = "disabled"
    document_matching_enabled: bool = False
    catalog_encoder_url: Literal["", "http://catalog-encoder:9079"] = ""
    ai_answer_mode: Literal["disabled", "in_process", "http"] = "disabled"
    ai_tools_recipe_enabled: bool = False
    ai_rag_recipe_enabled: bool = False
    ai_conversation_recipe_enabled: bool = False
    ai_agent_recipe_enabled: bool = False
    postgres_host: str | None = None
    postgres_port: int = Field(default=5432, ge=1, le=65535)
    postgres_db: str | None = None
    postgres_user: str | None = None
    postgres_password: SecretStr | None = None

    @model_validator(mode="before")
    @classmethod
    def resolve_postgres_url(cls, values: dict) -> dict:
        if "database_url" in values or not values.get("postgres_host"):
            return values
        required = ("postgres_db", "postgres_user", "postgres_password")
        if any(not values.get(name) for name in required):
            raise ValueError("POSTGRES_DB, POSTGRES_USER et POSTGRES_PASSWORD sont obligatoires avec POSTGRES_HOST.")
        password = values["postgres_password"]
        url = URL.create(
            "postgresql+psycopg", username=values["postgres_user"],
            password=password.get_secret_value() if isinstance(password, SecretStr) else password,
            host=values["postgres_host"], port=values.get("postgres_port", 5432),
            database=values["postgres_db"],
        )
        return {**values, "database_url": url.render_as_string(hide_password=False)}

    def signing_key(self) -> str:
        if self.jwt_secret is not None:
            key = self.jwt_secret.get_secret_value()
        else:
            try:
                key = self.jwt_secret_file.read_text(encoding="ascii").strip()
            except OSError:
                raise RuntimeError("Clé JWT absente. Exécuter scripts/init_secrets.py.") from None
        if len(key) < 48:
            raise RuntimeError("La clé JWT doit contenir au moins 48 caractères aléatoires.")
        return key

    @property
    def secure_cookies(self) -> bool:
        return self.app_env == "production"

    @field_validator("database_url")
    @classmethod
    def require_postgresql(cls, value: SecretStr) -> SecretStr:
        if not value.get_secret_value().startswith("postgresql+psycopg://"):
            raise ValueError("DATABASE_URL doit utiliser postgresql+psycopg://")
        return value

    @field_validator("cors_origins")
    @classmethod
    def reject_wildcard(cls, value: list[str]) -> list[str]:
        if any(origin == "*" or not origin.startswith(("http://", "https://")) for origin in value):
            raise ValueError("CORS exige des origines HTTP explicites")
        return value


@lru_cache
def get_settings() -> Settings:
    return Settings()

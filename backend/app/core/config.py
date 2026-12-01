from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env", env_file_encoding="utf-8", extra="ignore"
    )

    app_env: Literal["development", "test", "production"] = "development"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    # Identifiants publics fictifs de développement ; surcharge via DATABASE_URL/.env.
    database_url: SecretStr = SecretStr(
        "postgresql+psycopg://stockpilot:stockpilot_dev_only@localhost:5432/stockpilot"
    )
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

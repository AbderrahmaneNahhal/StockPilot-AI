from pathlib import Path

from pydantic import AnyHttpUrl, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="SPO_AI_", extra="ignore", hide_input_in_errors=True)

    db_host: str = "127.0.0.1"
    db_port: int = Field(default=5432, ge=1, le=65535)
    db_password_file: Path
    answer_public_key: Path
    max_inflight: int = Field(default=2, ge=1, le=8)
    body_timeout_seconds: float = Field(default=1.0, gt=0, le=5)
    e5_url: AnyHttpUrl | None = None
    llm_url: AnyHttpUrl | None = None
    reranker_url: AnyHttpUrl | None = None
    tool_origin: AnyHttpUrl | None = None
    tool_signing_key: Path | None = None
    retrieval_ledger: Path | None = None
    retrieval_ledger_id: str | None = None
    extractive_recipe_enabled: bool = False
    conversation_recipe_enabled: bool = False
    agent_recipe_enabled: bool = False
    llm_generation_enabled: bool = False
    llm_timeout_seconds: float = Field(default=8, gt=0, le=12)

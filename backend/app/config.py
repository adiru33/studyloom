from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

EMBEDDING_DIM = 768


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: Literal["development", "production", "test"] = "development"
    database_url: str = "postgresql+psycopg://studyloom:studyloom@localhost:5432/studyloom"
    redis_url: str = "redis://localhost:6379/0"
    jwt_secret: SecretStr
    cookie_secure: bool = False
    registration_open: bool = True
    access_minutes: int = Field(15, ge=5, le=60)
    refresh_days: int = Field(14, ge=1, le=60)
    storage_dir: Path = Path("./data")
    max_upload_mb: int = Field(25, ge=1, le=100)
    student_upload_mb: int = Field(10, ge=1, le=100)
    student_note_limit: int = Field(60, ge=1, le=1000)
    max_document_units: int = Field(1000, ge=1, le=3000)
    max_document_chars: int = Field(1_500_000, ge=1000, le=5_000_000)
    chunk_size: int = Field(900, ge=200, le=2200)
    chunk_overlap: int = Field(120, ge=0, le=400)
    top_k: int = Field(5, ge=1, le=8)
    similarity_threshold: float = Field(0.5, ge=0, lt=1)
    llm_provider: Literal["ollama", "groq", "openai", "mock"] = "ollama"
    llm_model: str = ""
    embedding_provider: Literal["ollama", "mock"] = "ollama"
    embedding_model: str = "nomic-embed-text:v1.5"
    ollama_url: str = "http://localhost:11434"
    groq_api_key: SecretStr = SecretStr("")
    openai_api_key: SecretStr = SecretStr("")
    openai_base_url: str = "https://api.openai.com/v1"
    ai_timeout_seconds: float = Field(90, ge=2, le=180)
    allow_hosted_ai: bool = False
    auth_requests_per_minute: int = Field(12, ge=1, le=120)
    chat_requests_per_minute: int = Field(8, ge=1, le=120)
    admin_email: str = ""
    admin_password: SecretStr = SecretStr("")
    admin_name: str = "Studyloom Admin"

    @model_validator(mode="after")
    def validate_configuration(self):
        if len(self.jwt_secret.get_secret_value()) < 32:
            raise ValueError("JWT_SECRET must contain at least 32 characters.")
        if self.chunk_overlap >= self.chunk_size:
            raise ValueError("CHUNK_OVERLAP must be less than CHUNK_SIZE.")
        if self.app_env == "production" and not self.cookie_secure:
            raise ValueError("COOKIE_SECURE must be enabled in production.")
        if "mock" in (self.llm_provider, self.embedding_provider) and self.app_env != "test":
            raise ValueError("Mock providers require APP_ENV=test.")
        if self.llm_provider in {"openai", "groq"}:
            key = self.groq_api_key if self.llm_provider == "groq" else self.openai_api_key
            if not self.allow_hosted_ai or not key.get_secret_value():
                raise ValueError("Set ALLOW_HOSTED_AI and the provider API key.")
        return self

    @property
    def embedding_revision(self) -> str:
        return f"{self.embedding_provider}:{self.embedding_model}"


@lru_cache
def settings() -> Settings:
    return Settings()

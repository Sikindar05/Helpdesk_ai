"""Centralized application configuration loaded from environment variables."""

from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

# Project root directory (parent of `app/`)
BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """Typed, validated settings for HelpDesk AI.

    Values are read from environment variables first, then from `.env` in the
    project root. Secrets use ``SecretStr`` so they are masked in logs and reprs.
    """

    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Application
    app_name: str = Field(default="HelpDesk AI")
    app_env: str = Field(default="development")
    log_level: str = Field(default="INFO")

    # Groq API (LLM + Whisper STT)
    groq_api_key: SecretStr = Field(default=SecretStr(""))
    groq_model: str = Field(default="openai/gpt-oss-120b")
    groq_fallback_model: str = Field(default="openai/gpt-oss-20b")
    whisper_model: str = Field(default="whisper-large-v3-turbo")
    groq_base_url: str = Field(default="https://api.groq.com/openai/v1")

    # Embeddings & RAG / Qdrant
    embedding_model: str = Field(
        default="sentence-transformers/all-MiniLM-L6-v2"
    )
    qdrant_collection: str = Field(default="hr_it_policies")
    qdrant_url: str | None = Field(default=None)
    qdrant_api_key: SecretStr | None = Field(default=None)
    qdrant_local_path: Path = Field(default=BASE_DIR / "qdrant_local")
    documents_dir: Path = Field(default=BASE_DIR / "documents")
    rag_top_k: int = Field(default=6, ge=1, le=20)
    rag_score_threshold: float = Field(default=0.40, ge=0.0, le=1.0)
    chunk_size_words: int = Field(default=180, ge=50, le=500)
    chunk_overlap_words: int = Field(default=30, ge=0, le=150)

    # PostgreSQL (synthetic employee, device, ticket & session data)
    database_url: SecretStr = Field(
        default=SecretStr("postgresql://helpdesk:helpdesk@localhost:5432/helpdesk")
    )

    # Demonstration session auth (HttpOnly cookies)
    session_cookie_name: str = Field(default="helpdesk_session")
    session_ttl_minutes: int = Field(default=60, ge=5, le=1440)
    session_cookie_secure: bool = Field(default=False)

    @property
    def adk_model_name(self) -> str:
        """Model string formatted for Google ADK's LiteLLM Groq connector."""
        if self.groq_model.startswith("groq/"):
            return self.groq_model
        return f"groq/{self.groq_model}"

    @property
    def adk_fallback_model_name(self) -> str:
        """Fallback model string formatted for Google ADK's LiteLLM Groq connector."""
        if self.groq_fallback_model.startswith("groq/"):
            return self.groq_fallback_model
        return f"groq/{self.groq_fallback_model}"

    @property
    def has_groq_api_key(self) -> bool:
        """Return True when a non-placeholder Groq API key is configured."""
        value = self.groq_api_key.get_secret_value().strip()
        return bool(value) and value != "your_groq_api_key_here"


@lru_cache
def get_settings() -> Settings:
    """Return a cached Settings instance so `.env` is parsed only once."""
    return Settings()

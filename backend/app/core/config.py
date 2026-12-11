from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    app_name: str = "Nexus AI API"
    app_env: str = "development"
    database_url: SecretStr | None = None
    jwt_secret_key: SecretStr | None = None
    jwt_access_token_expire_minutes: int = Field(default=30, gt=0, le=1440)
    demo_admin_email: str = "admin@northstar-outfitters.demo"
    demo_admin_password: SecretStr | None = None
    demo_agent_email: str = "support@northstar-outfitters.demo"
    demo_agent_password: SecretStr | None = None
    gemini_api_key: SecretStr | None = None
    llm_provider: str = "gemini"
    llm_model: str = "gemini-3.8-flash"
    embedding_provider: str = "gemini"
    embedding_model: str = "gemini-embedding-001"
    embedding_dimensions: int = Field(default=1536, ge=128, le=3072)
    provider_retry_attempts: int = Field(default=3, ge=1, le=5)
    provider_retry_initial_delay_seconds: float = Field(default=1.0, ge=0, le=10)
    provider_retry_max_delay_seconds: float = Field(default=8.0, ge=1, le=60)
    provider_retry_jitter: float = Field(default=0.5, ge=0, le=1)
    upload_directory: Path = PROJECT_ROOT / "uploads"
    max_upload_size_mb: int = Field(default=10, ge=1, le=50)
    document_chunk_size_chars: int = Field(default=1200, ge=200, le=8000)
    document_chunk_overlap_chars: int = Field(default=180, ge=0, le=2000)
    max_pdf_pages: int = Field(default=250, ge=1, le=2000)
    rag_default_top_k: int = Field(default=5, ge=1, le=20)
    rag_max_top_k: int = Field(default=10, ge=1, le=50)
    rag_min_similarity: float = Field(default=0.15, ge=-1, le=1)
    cors_origins: list[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:4173",
    ]

    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_ignore_empty=True,
        extra="ignore",
    )

    @model_validator(mode="after")
    def validate_rag_settings(self) -> "Settings":
        if self.document_chunk_overlap_chars >= self.document_chunk_size_chars:
            raise ValueError("Document chunk overlap must be smaller than chunk size")
        if self.rag_default_top_k > self.rag_max_top_k:
            raise ValueError("Default retrieval count cannot exceed the maximum")
        if self.llm_provider != "gemini":
            raise ValueError("LLM_PROVIDER must be gemini")
        if self.embedding_provider != "gemini":
            raise ValueError("EMBEDDING_PROVIDER must be gemini")
        if self.llm_model != "gemini-3.8-flash":
            raise ValueError("LLM_MODEL must be the verified free-tier gemini-3.8-flash model")
        if self.embedding_model != "gemini-embedding-001":
            raise ValueError("EMBEDDING_MODEL must be gemini-embedding-001")
        if self.embedding_dimensions != 1536:
            raise ValueError("EMBEDDING_DIMENSIONS must be 1536 for the current pgvector schema")
        if self.provider_retry_max_delay_seconds < self.provider_retry_initial_delay_seconds:
            raise ValueError("Provider retry maximum delay must be at least the initial delay")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()

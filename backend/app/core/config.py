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
    openai_api_key: SecretStr | None = None
    openai_model: str = "gpt-4.1-mini"
    embedding_provider: str = "openai"
    embedding_model: str = "text-embedding-3-small"
    embedding_api_key: SecretStr | None = None
    embedding_base_url: str | None = None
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
        if self.embedding_provider not in {"openai", "openai_compatible"}:
            raise ValueError("EMBEDDING_PROVIDER must be openai or openai_compatible")
        if self.embedding_provider == "openai_compatible" and not self.embedding_base_url:
            raise ValueError("EMBEDDING_BASE_URL is required for openai_compatible")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()

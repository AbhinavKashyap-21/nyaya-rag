from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import AliasChoices, Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.core.security import parse_rate_limit


class Settings(BaseSettings):
    """Validated runtime configuration for Nyaya-RAG."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=True,
    )

    google_api_key: str | None = Field(default=None, alias="GOOGLE_API_KEY")
    nyaya_env: str = Field(default="development", alias="NYAYA_ENV")
    nyaya_require_api_key: bool = Field(default=False, alias="NYAYA_REQUIRE_API_KEY")
    nyaya_adk_model: str = Field(default="gemini-3.5-flash-lite", alias="NYAYA_ADK_MODEL")
    llm_provider: Literal["gemini", "ollama", "nvidia"] = Field(
        default="gemini",
        validation_alias=AliasChoices("NYAYA_LLM_PROVIDER", "LLM_PROVIDER"),
    )
    nvidia_api_key: str | None = Field(
        default=None,
        validation_alias=AliasChoices("NYAYA_NVIDIA_API_KEY", "NVIDIA_API_KEY"),
    )
    nvidia_base_url: str = Field(
        default="https://integrate.api.nvidia.com/v1",
        validation_alias=AliasChoices("NYAYA_NVIDIA_BASE_URL", "NVIDIA_BASE_URL"),
    )
    nvidia_model: str = Field(
        default="nvidia/nemotron-3-ultra-550b-a55b",
        validation_alias=AliasChoices("NYAYA_NVIDIA_MODEL", "NVIDIA_MODEL"),
    )
    nvidia_timeout_seconds: float = Field(
        default=30.0,
        gt=0.0,
        validation_alias=AliasChoices("NYAYA_NVIDIA_TIMEOUT_SECONDS", "NVIDIA_TIMEOUT_SECONDS"),
    )
    ollama_base_url: str = Field(
        default="http://localhost:11434",
        validation_alias=AliasChoices("NYAYA_OLLAMA_BASE_URL", "OLLAMA_BASE_URL"),
    )
    ollama_model: str = Field(
        default="llama3.2:latest",
        validation_alias=AliasChoices("NYAYA_OLLAMA_MODEL", "OLLAMA_MODEL"),
    )
    enable_ollama_fallback: bool = Field(
        default=True,
        validation_alias=AliasChoices("NYAYA_ENABLE_OLLAMA_FALLBACK", "ENABLE_OLLAMA_FALLBACK"),
    )
    ollama_timeout_seconds: float = Field(
        default=25.0,
        gt=0.0,
        validation_alias=AliasChoices("NYAYA_OLLAMA_TIMEOUT_SECONDS", "OLLAMA_TIMEOUT_SECONDS"),
    )
    nyaya_research_model: str | None = Field(default=None, alias="NYAYA_RESEARCH_MODEL")
    nyaya_verifier_model: str | None = Field(default=None, alias="NYAYA_VERIFIER_MODEL")
    nyaya_db_path: Path = Field(default=Path("./data/nyaya_rag.db"), alias="NYAYA_DB_PATH")
    nyaya_chroma_dir: Path = Field(default=Path("./data/chroma"), alias="NYAYA_CHROMA_DIR")
    nyaya_eval_dataset: Path = Field(
        default=Path("evals/golden_set.json"),
        alias="NYAYA_EVAL_DATASET",
    )
    nyaya_default_top_k: int = Field(default=5, ge=1, le=20, alias="NYAYA_DEFAULT_TOP_K")
    nyaya_enable_reranker: bool = Field(default=False, alias="NYAYA_ENABLE_RERANKER")
    nyaya_query_rate_limit: str = Field(default="20/minute", alias="NYAYA_QUERY_RATE_LIMIT")
    nyaya_cors_origins: str = Field(
        default="http://localhost:5173,http://127.0.0.1:5173",
        alias="NYAYA_CORS_ORIGINS",
    )
    nyaya_admin_api_key: str | None = Field(default=None, alias="NYAYA_ADMIN_API_KEY")
    nyaya_step_timeout_seconds: float = Field(
        default=30.0,
        gt=0.0,
        alias="NYAYA_STEP_TIMEOUT_SECONDS",
    )
    nyaya_synthesis_timeout_s: float = Field(
        default=45.0,
        gt=0.0,
        alias="NYAYA_SYNTHESIS_TIMEOUT_S",
    )
    nyaya_max_synthesis_chunks: int = Field(
        default=6,
        ge=1,
        le=12,
        alias="NYAYA_MAX_SYNTHESIS_CHUNKS",
    )
    nyaya_max_retries: int = Field(default=2, ge=0, le=5, alias="NYAYA_MAX_RETRIES")
    nyaya_max_request_bytes: int = Field(
        default=65536,
        ge=1024,
        le=10_485_760,
        alias="NYAYA_MAX_REQUEST_BYTES",
    )
    otel_exporter_otlp_endpoint: str | None = Field(
        default=None,
        alias="OTEL_EXPORTER_OTLP_ENDPOINT",
    )

    @field_validator("nyaya_query_rate_limit")
    @classmethod
    def validate_rate_limit(cls, value: str) -> str:
        parse_rate_limit(value)
        return value.strip()

    @model_validator(mode="after")
    def validate_production_constraints(self) -> Settings:
        is_prod = self.nyaya_env.strip().lower() == "production"
        if self.llm_provider == "gemini" and (self.nyaya_require_api_key or is_prod):
            key = (self.google_api_key or "").strip()
            if not key or key == "your-gemini-api-key":
                raise ValueError(
                    "GOOGLE_API_KEY must be set to a valid Gemini API key when "
                    "NYAYA_REQUIRE_API_KEY=true or NYAYA_ENV=production."
                )
        if self.llm_provider == "nvidia" and (self.nyaya_require_api_key or is_prod):
            nkey = (self.nvidia_api_key or "").strip()
            if not nkey:
                raise ValueError(
                    "NVIDIA_API_KEY must be set when LLM_PROVIDER=nvidia and "
                    "NYAYA_REQUIRE_API_KEY=true or NYAYA_ENV=production."
                )

        origins = self.cors_origin_list
        if not origins:
            raise ValueError("NYAYA_CORS_ORIGINS must specify at least one allowed origin.")
        if (self.nyaya_require_api_key or is_prod) and "*" in origins:
            raise ValueError(
                "NYAYA_CORS_ORIGINS cannot contain wildcard '*' when "
                "NYAYA_REQUIRE_API_KEY=true or NYAYA_ENV=production."
            )
        return self

    @property
    def effective_research_model(self) -> str:
        model = (self.nyaya_research_model or "").strip()
        return model if model else self.nyaya_adk_model

    @property
    def effective_verifier_model(self) -> str:
        model = (self.nyaya_verifier_model or "").strip()
        return model if model else self.nyaya_adk_model

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.nyaya_cors_origins.split(",") if origin.strip()]


def get_settings() -> Settings:
    """Loads and validates application settings from environment / .env."""
    return Settings()

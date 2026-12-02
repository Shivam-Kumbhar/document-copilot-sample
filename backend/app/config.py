"""Backend configuration loaded from environment variables."""

from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[1]


class Settings(BaseSettings):
    """Validated application settings."""

    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: Literal["development", "staging", "production"] = Field(
        default="development",
        description="Deployment environment for the backend.",
    )
    supabase_url: str = Field(description="Supabase project URL.")
    supabase_anon_key: SecretStr = Field(description="Supabase anonymous key.")
    supabase_service_role_key: SecretStr = Field(
        description="Supabase service-role key.",
    )
    database_url: SecretStr = Field(
        description="PostgreSQL connection URL for migrations and database access.",
    )
    openai_api_key: SecretStr = Field(description="OpenAI-compatible provider API key.")
    openai_embedding_api_key: SecretStr = Field(
        description="API key for the OpenAI-compatible embedding endpoint.",
    )
    openai_base_url: str = Field(
        default="http://localhost:1234/v1",
        description="OpenAI-compatible base URL (LM Studio: http://localhost:1234/v1).",
    )
    openai_embedding_base_url: str = Field(
        default="http://127.0.0.1:1234/v1",
        description="OpenAI-compatible base URL for LM Studio embeddings.",
    )
    openai_chat_model: str = Field(
        description="Chat model identifier for the OpenAI-compatible provider.",
    )
    openai_embedding_model: str = Field(
        description="Embedding model used for document retrieval.",
    )
    openai_embedding_dimensions: Annotated[int, Field(ge=1024, le=1024)] = Field(
        default=1024,
        description="Embedding vector dimensions.",
    )
    allowed_origins: Annotated[list[str], NoDecode] = Field(
        description="Browser origins allowed to call the API.",
    )

    @field_validator("allowed_origins", mode="before")
    @classmethod
    def parse_allowed_origins(cls, value: str | list[str]) -> list[str]:
        """Parse comma-separated origins from the environment."""
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value

    @property
    def cors_origins(self) -> list[str]:
        """Allow both common Vite hostnames during local development."""
        if self.app_env == "development":
            return list(
                dict.fromkeys(
                    [
                        *self.allowed_origins,
                        "http://localhost:5173",
                        "http://127.0.0.1:5173",
                    ]
                )
            )
        return self.allowed_origins


settings = Settings()

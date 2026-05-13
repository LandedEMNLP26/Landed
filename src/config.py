"""Application settings from environment variables."""

from __future__ import annotations

from pathlib import Path

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_PROJECT_ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # groq = primary (default). anthropic|claude = Sonnet primary. openai = ChatGPT/OpenAI cloud.
    # ollama = local. Matches env LLM_PROVIDER.
    llm_provider: str = "groq"
    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "mistral"

    groq_api_key: str = ""
    groq_model: str = "llama-3.1-8b-instant"
    # Larger Groq model used for the retry/fallback tier (better accuracy than 8b-instant).
    groq_fallback_model: str = "llama-3.3-70b-versatile"

    anthropic_api_key: str = ""
    # Only used when LLM_PROVIDER=anthropic (must match Anthropic console model id).
    anthropic_fallback_model: str = "claude-haiku-4-5-20251001"

    openai_api_key: str = ""
    openai_model: str = "gpt-4o"
    vector_store_path: Path = Path("data/chroma_db")
    data_dir: Path = Path("data")
    query_log_db: Path = Path("data/query_log.db")

    # API protection (P0 scale path). Off by default for local demos.
    landed_require_api_key: bool = False
    landed_api_keys: str = ""
    # 0 = disabled. Per-instance limiter; use Redis or gateway for multi-replica.
    landed_rate_limit_land_cost_per_minute: int = 0

    def landed_allowed_api_keys(self) -> set[str]:
        return {k.strip() for k in self.landed_api_keys.split(",") if k.strip()}

    @model_validator(mode="after")
    def _resolve_project_paths(self):
        """Anchor relative paths to the repository root (parent of `src/`)."""
        if not self.data_dir.is_absolute():
            object.__setattr__(self, "data_dir", (_PROJECT_ROOT / self.data_dir).resolve())
        if not self.vector_store_path.is_absolute():
            object.__setattr__(
                self,
                "vector_store_path",
                (_PROJECT_ROOT / self.vector_store_path).resolve(),
            )
        if not self.query_log_db.is_absolute():
            object.__setattr__(
                self,
                "query_log_db",
                (_PROJECT_ROOT / self.query_log_db).resolve(),
            )
        return self


def get_settings() -> Settings:
    return Settings()

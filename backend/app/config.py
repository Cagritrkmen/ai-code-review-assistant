"""Application settings loaded from environment variables (or a .env file).

Secrets (e.g. future API keys) live only here on the server side and are
never sent to the browser.
"""

from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

ProviderName = Literal["mock", "ollama"]
PromptVersion = Literal["v1", "v2"]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Which LLM provider adapter to use.
    llm_provider: ProviderName = "mock"
    prompt_version: PromptVersion = "v2"

    # Local Ollama server (free, code never leaves the machine).
    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "qwen2.5-coder:7b"

    # Reliability controls.
    llm_timeout_seconds: float = Field(default=60.0, gt=0)
    llm_max_retries: int = Field(default=1, ge=0, le=3)
    max_concurrent_reviews: int = Field(default=4, ge=1)

    # Deterministic static analysis (Ruff, Python only) merged with LLM findings.
    static_analysis: bool = True
    static_timeout_seconds: float = Field(default=10.0, gt=0)

    # Input limits protect latency, cost and the model's context window.
    max_code_chars: int = Field(default=100_000, ge=1)
    max_code_lines: int = Field(default=2_000, ge=1)


@lru_cache
def get_settings() -> Settings:
    """Return a cached Settings instance (read env once per process)."""
    return Settings()

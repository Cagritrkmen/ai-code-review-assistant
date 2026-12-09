"""Application settings loaded from environment variables (or a .env file).

Secrets (e.g. future API keys) live only here on the server side and are
never sent to the browser.
"""

from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Which LLM provider adapter to use. Only "mock" exists in Milestone 1.
    llm_provider: Literal["mock"] = "mock"

    # Input limits protect latency, cost and the model's context window.
    max_code_chars: int = 100_000
    max_code_lines: int = 2_000


@lru_cache
def get_settings() -> Settings:
    """Return a cached Settings instance (read env once per process)."""
    return Settings()

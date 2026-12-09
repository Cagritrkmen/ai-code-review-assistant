"""The provider adapter interface.

Every provider (mock, Ollama, hosted API) implements the same method, so the
rest of the pipeline does not care which one is active. Providers return the
RAW TEXT the model produced; parsing and validation happen elsewhere, because
real models can return malformed JSON and we must handle it in one place.
"""

from abc import ABC, abstractmethod


class ProviderError(Exception):
    """The provider could not produce a response (network, timeout, ...)."""


class LLMProvider(ABC):
    name: str

    @abstractmethod
    async def complete(self, system_prompt: str, user_prompt: str) -> str:
        """Send the prompts to the model and return its raw text output."""

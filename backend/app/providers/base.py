"""The provider adapter interface.

Every provider (mock, Ollama, a future hosted API) implements the same
method, so the rest of the pipeline does not care which one is active.
Providers return the RAW TEXT the model produced; parsing and validation
happen in one place (app/validation.py), because real models can return
malformed JSON.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass


class ProviderError(Exception):
    """The provider could not produce a response (network, HTTP error, ...)."""


@dataclass(frozen=True)
class ProviderResponse:
    text: str
    # Token counts when the provider reports them; None otherwise.
    input_tokens: int | None = None
    output_tokens: int | None = None


class LLMProvider(ABC):
    name: str
    # True if submitted code leaves this machine (hosted APIs). The UI must
    # warn the user before sending code to an external provider.
    external: bool = False

    @abstractmethod
    async def complete(self, system_prompt: str, user_prompt: str) -> ProviderResponse:
        """Send the prompts to the model and return its raw text output."""

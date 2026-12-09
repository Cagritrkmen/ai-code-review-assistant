"""Ollama provider: a local LLM server, so code never leaves the machine.

Uses the /api/chat endpoint with:
- `format`: a JSON schema, so Ollama constrains generation to that shape
  (structured output). We still validate afterwards; constraints reduce
  malformed output but do not guarantee correct content.
- `temperature: 0`: as deterministic as the model allows, which makes
  reviews and evaluation runs more reproducible.
"""

import httpx

from app.providers.base import LLMProvider, ProviderError, ProviderResponse
from app.schemas import ReviewResult


class OllamaProvider(LLMProvider):
    name = "ollama"
    external = False

    def __init__(
        self,
        base_url: str,
        model: str,
        timeout_seconds: float,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._model = model
        self._timeout = timeout_seconds
        # Tests inject httpx.MockTransport; production uses the network.
        self._transport = transport

    async def complete(self, system_prompt: str, user_prompt: str) -> ProviderResponse:
        payload = {
            "model": self._model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "stream": False,
            "format": ReviewResult.model_json_schema(),
            "options": {"temperature": 0},
        }
        try:
            async with httpx.AsyncClient(
                base_url=self._base_url, timeout=self._timeout, transport=self._transport
            ) as client:
                response = await client.post("/api/chat", json=payload)
        except httpx.TimeoutException as exc:
            # Same type asyncio.wait_for raises, so the service maps both to 504.
            raise TimeoutError("Ollama request timed out") from exc
        except httpx.HTTPError as exc:
            raise ProviderError(f"could not reach Ollama at {self._base_url}") from exc

        if response.status_code != 200:
            # Ollama returns e.g. 404 when the model has not been pulled.
            raise ProviderError(f"Ollama returned HTTP {response.status_code}")

        try:
            body = response.json()
            text = body["message"]["content"]
        except (ValueError, KeyError, TypeError) as exc:
            raise ProviderError("unexpected Ollama response format") from exc
        if not isinstance(text, str):
            raise ProviderError("unexpected Ollama response format")

        return ProviderResponse(
            text=text,
            input_tokens=body.get("prompt_eval_count"),
            output_tokens=body.get("eval_count"),
        )

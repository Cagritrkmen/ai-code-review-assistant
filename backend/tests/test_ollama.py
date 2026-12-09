"""OllamaProvider tests with a fake HTTP transport (no real model, no network)."""

import asyncio
import json

import httpx
import pytest

from app.providers.base import ProviderError
from app.providers.ollama import OllamaProvider


def _provider(handler) -> OllamaProvider:
    return OllamaProvider(
        base_url="http://ollama.test",
        model="test-model",
        timeout_seconds=5,
        transport=httpx.MockTransport(handler),
    )


def _run(provider: OllamaProvider):
    return asyncio.run(provider.complete("SYSTEM", "USER"))


def test_success_returns_text_and_token_usage() -> None:
    seen: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["path"] = request.url.path
        seen["body"] = json.loads(request.content)
        return httpx.Response(
            200,
            json={"message": {"content": '{"x": 1}'}, "prompt_eval_count": 120, "eval_count": 30},
        )

    response = _run(_provider(handler))
    assert response.text == '{"x": 1}'
    assert (response.input_tokens, response.output_tokens) == (120, 30)
    body = seen["body"]
    assert seen["path"] == "/api/chat"
    assert body["model"] == "test-model"
    assert body["stream"] is False
    assert body["options"]["temperature"] == 0
    assert body["format"]["type"] == "object"  # JSON schema for structured output
    assert [m["role"] for m in body["messages"]] == ["system", "user"]


def test_missing_model_raises_provider_error() -> None:
    provider = _provider(lambda request: httpx.Response(404, json={"error": "model not found"}))
    with pytest.raises(ProviderError, match="HTTP 404"):
        _run(provider)


def test_connection_error_raises_provider_error() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    with pytest.raises(ProviderError, match="could not reach"):
        _run(_provider(handler))


def test_http_timeout_raises_timeout_error() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow", request=request)

    with pytest.raises(TimeoutError):
        _run(_provider(handler))


def test_unexpected_body_raises_provider_error() -> None:
    provider = _provider(lambda request: httpx.Response(200, json={"unexpected": True}))
    with pytest.raises(ProviderError, match="unexpected"):
        _run(provider)

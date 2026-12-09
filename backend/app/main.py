"""FastAPI application: HTTP routes and error-to-status-code mapping."""

import asyncio
import logging
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, status

from app.config import Settings, get_settings
from app.providers.base import LLMProvider
from app.providers.mock import MockProvider
from app.providers.ollama import OllamaProvider
from app.review_service import (
    InputTooLargeError,
    ProviderTimeoutError,
    ProviderUnavailableError,
    ReviewOutputError,
    ServiceBusyError,
    run_review,
)
from app.schemas import HealthResponse, ReviewRequest, ReviewResponse

logging.basicConfig(level=logging.INFO)

app = FastAPI(
    title="AI Code Review Assistant API",
    version="0.2.0",
    description="Advisory code review. Submitted code is treated as data and never executed.",
)

SettingsDep = Annotated[Settings, Depends(get_settings)]

# One process-wide pool of review slots (bounded concurrency).
_review_slots = asyncio.Semaphore(get_settings().max_concurrent_reviews)


def get_review_slots() -> asyncio.Semaphore:
    return _review_slots


def get_provider(settings: SettingsDep) -> LLMProvider:
    """Dependency that picks the provider adapter. Tests override this."""
    if settings.llm_provider == "ollama":
        return OllamaProvider(
            base_url=settings.ollama_base_url,
            model=settings.ollama_model,
            timeout_seconds=settings.llm_timeout_seconds,
        )
    return MockProvider()


ProviderDep = Annotated[LLMProvider, Depends(get_provider)]
SlotsDep = Annotated[asyncio.Semaphore, Depends(get_review_slots)]


@app.get("/health", response_model=HealthResponse)
def health(settings: SettingsDep, provider: ProviderDep) -> HealthResponse:
    return HealthResponse(
        status="ok",
        provider=provider.name,
        external=provider.external,
        prompt_version=settings.prompt_version,
    )


@app.get("/api/health", response_model=HealthResponse, include_in_schema=False)
def api_health(settings: SettingsDep, provider: ProviderDep) -> HealthResponse:
    """Same as /health, reachable through the frontend's /api proxy."""
    return health(settings, provider)


@app.post("/api/reviews", response_model=ReviewResponse)
async def create_review(
    request: ReviewRequest, provider: ProviderDep, settings: SettingsDep, slots: SlotsDep
) -> ReviewResponse:
    try:
        return await run_review(request, provider, settings, slots)
    except InputTooLargeError as exc:
        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, detail=str(exc)) from exc
    except ServiceBusyError as exc:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="The reviewer is busy. Please try again in a moment.",
        ) from exc
    except ProviderTimeoutError as exc:
        raise HTTPException(
            status.HTTP_504_GATEWAY_TIMEOUT,
            detail="The review provider did not respond in time.",
        ) from exc
    except ProviderUnavailableError as exc:
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY,
            detail="The review provider is unavailable. Check that it is running.",
        ) from exc
    except ReviewOutputError as exc:
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY,
            detail="The review provider returned an invalid response. Please try again.",
        ) from exc

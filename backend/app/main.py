"""FastAPI application: HTTP routes and error-to-status-code mapping."""

import logging
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, status

from app.config import Settings, get_settings
from app.providers.base import LLMProvider
from app.providers.mock import MockProvider
from app.review_service import InputTooLargeError, ReviewOutputError, run_review
from app.schemas import HealthResponse, ReviewRequest, ReviewResponse

logging.basicConfig(level=logging.INFO)

app = FastAPI(
    title="AI Code Review Assistant API",
    version="0.1.0",
    description="Advisory code review. Submitted code is treated as data and never executed.",
)

SettingsDep = Annotated[Settings, Depends(get_settings)]


def get_provider(settings: SettingsDep) -> LLMProvider:
    """Dependency that picks the provider adapter. Tests override this."""
    if settings.llm_provider == "mock":
        return MockProvider()
    raise RuntimeError(f"unsupported provider: {settings.llm_provider}")


ProviderDep = Annotated[LLMProvider, Depends(get_provider)]


@app.get("/health", response_model=HealthResponse)
def health(settings: SettingsDep) -> HealthResponse:
    return HealthResponse(status="ok", provider=settings.llm_provider)


@app.post("/api/reviews", response_model=ReviewResponse)
async def create_review(
    request: ReviewRequest, provider: ProviderDep, settings: SettingsDep
) -> ReviewResponse:
    try:
        return await run_review(request, provider, settings)
    except InputTooLargeError as exc:
        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, detail=str(exc)) from exc
    except ReviewOutputError as exc:
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY,
            detail="The review provider returned an invalid response. Please try again.",
        ) from exc

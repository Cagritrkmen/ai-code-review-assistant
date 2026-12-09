"""Review pipeline orchestration: limits -> prompt -> provider -> validation.

This module knows nothing about HTTP. It raises domain errors and main.py
translates them to status codes, which keeps the pipeline easy to test.
"""

import logging
import time

from pydantic import ValidationError

from app.config import Settings
from app.prompts import build_prompts, split_lines
from app.providers.base import LLMProvider
from app.schemas import ReviewRequest, ReviewResponse, ReviewResult

logger = logging.getLogger(__name__)


class InputTooLargeError(Exception):
    """Submitted code exceeds the configured size limits."""


class ReviewOutputError(Exception):
    """The provider returned output that is not valid JSON for our schema."""


async def run_review(
    request: ReviewRequest, provider: LLMProvider, settings: Settings
) -> ReviewResponse:
    line_count = len(split_lines(request.code))
    if len(request.code) > settings.max_code_chars:
        raise InputTooLargeError(f"code exceeds {settings.max_code_chars} characters")
    if line_count > settings.max_code_lines:
        raise InputTooLargeError(f"code exceeds {settings.max_code_lines} lines")

    system_prompt, user_prompt = build_prompts(request)

    started = time.perf_counter()
    raw_output = await provider.complete(system_prompt, user_prompt)
    latency_ms = int((time.perf_counter() - started) * 1000)

    try:
        result = ReviewResult.model_validate_json(raw_output)
    except ValidationError as exc:
        # Never log raw output: it may echo the user's private code.
        logger.warning(
            "invalid provider output provider=%s errors=%d", provider.name, exc.error_count()
        )
        raise ReviewOutputError("provider returned invalid review output") from exc

    # Metadata only; the source code itself is never logged.
    logger.info(
        "review ok provider=%s language=%s lines=%d findings=%d latency_ms=%d",
        provider.name,
        request.language.value,
        line_count,
        len(result.findings),
        latency_ms,
    )
    return ReviewResponse(**result.model_dump(), provider=provider.name, latency_ms=latency_ms)

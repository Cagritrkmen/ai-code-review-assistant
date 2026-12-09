"""Review pipeline orchestration.

limits -> concurrency slot -> prompt -> provider (timeout) -> parse/validate
       -> bounded retry on invalid output -> line grounding -> response

This module knows nothing about HTTP. It raises domain errors and main.py
translates them to status codes, which keeps the pipeline easy to test and
lets the evaluation harness call it directly.
"""

import asyncio
import logging
import time

from app.config import Settings
from app.prompts import build_prompts, build_repair_prompt, split_lines
from app.providers.base import LLMProvider, ProviderError
from app.schemas import ReviewRequest, ReviewResponse, ReviewResult, Usage
from app.validation import OutputValidationError, ground_findings, parse_review

logger = logging.getLogger(__name__)


class InputTooLargeError(Exception):
    """Submitted code exceeds the configured size limits."""


class ServiceBusyError(Exception):
    """All review slots are in use; the client should retry later."""


class ProviderTimeoutError(Exception):
    """The provider did not answer within the configured timeout."""


class ProviderUnavailableError(Exception):
    """The provider failed (unreachable, HTTP error, unexpected format)."""


class ReviewOutputError(Exception):
    """The provider kept returning invalid output after all retries."""


def _add(a: int | None, b: int | None) -> int | None:
    return b if a is None else a if b is None else a + b


async def run_review(
    request: ReviewRequest,
    provider: LLMProvider,
    settings: Settings,
    slots: asyncio.Semaphore,
) -> ReviewResponse:
    line_count = len(split_lines(request.code))
    if len(request.code) > settings.max_code_chars:
        raise InputTooLargeError(f"code exceeds {settings.max_code_chars} characters")
    if line_count > settings.max_code_lines:
        raise InputTooLargeError(f"code exceeds {settings.max_code_lines} lines")

    # Fail fast instead of queueing: an LLM call can take many seconds, and
    # an unbounded queue would turn a traffic spike into timeouts for all.
    if slots.locked():
        raise ServiceBusyError("too many reviews in progress")

    async with slots:
        return await _review_with_retries(request, provider, settings, line_count)


async def _review_with_retries(
    request: ReviewRequest, provider: LLMProvider, settings: Settings, line_count: int
) -> ReviewResponse:
    system_prompt, base_user_prompt = build_prompts(request, settings.prompt_version)
    user_prompt = base_user_prompt
    usage = Usage()
    started = time.perf_counter()
    max_attempts = 1 + settings.llm_max_retries

    result: ReviewResult | None = None
    attempt = 0
    for attempt in range(1, max_attempts + 1):
        try:
            response = await asyncio.wait_for(
                provider.complete(system_prompt, user_prompt), settings.llm_timeout_seconds
            )
        except TimeoutError as exc:
            raise ProviderTimeoutError("provider timed out") from exc
        except ProviderError as exc:
            logger.warning("provider error provider=%s error=%s", provider.name, exc)
            raise ProviderUnavailableError(str(exc)) from exc

        usage = Usage(
            input_tokens=_add(usage.input_tokens, response.input_tokens),
            output_tokens=_add(usage.output_tokens, response.output_tokens),
        )
        try:
            result = parse_review(response.text)
            break
        except OutputValidationError as exc:
            # Never log raw output: it may echo the user's private code.
            logger.warning(
                "invalid provider output provider=%s attempt=%d/%d",
                provider.name, attempt, max_attempts,
            )
            user_prompt = build_repair_prompt(base_user_prompt, exc.summary)

    if result is None:
        raise ReviewOutputError("provider returned invalid output after retries")

    grounded, dropped = ground_findings(result, line_count)
    latency_ms = int((time.perf_counter() - started) * 1000)

    # Metadata only; the source code itself is never logged.
    logger.info(
        "review ok provider=%s prompt=%s language=%s lines=%d findings=%d dropped=%d "
        "attempts=%d latency_ms=%d",
        provider.name, settings.prompt_version, request.language.value, line_count,
        len(grounded.findings), dropped, attempt, latency_ms,
    )
    return ReviewResponse(
        **grounded.model_dump(),
        provider=provider.name,
        latency_ms=latency_ms,
        prompt_version=settings.prompt_version,
        attempts=attempt,
        usage=usage,
    )

"""Review pipeline orchestration.

limits -> concurrency slot -> ┬ prompt -> provider (timeout) -> parse/validate
                              │   -> bounded retry on invalid output -> line grounding
                              └ Ruff static analysis (Python, in a worker thread)
       -> merge LLM + static findings -> response

This module knows nothing about HTTP. It raises domain errors and main.py
translates them to status codes, which keeps the pipeline easy to test and
lets the evaluation harness call it directly.
"""

import asyncio
import logging
import time
from dataclasses import dataclass

from app.config import Settings
from app.merge import merge_findings
from app.prompts import build_prompts, build_repair_prompt, split_lines
from app.providers.base import LLMProvider, ProviderError
from app.schemas import Language, ReviewRequest, ReviewResponse, ReviewResult, Usage
from app.static_analysis import StaticAnalysisError, StaticIssue, run_ruff
from app.validation import OutputValidationError, ground_findings, parse_review

MAX_STATIC_FINDINGS = 50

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
        started = time.perf_counter()
        # Ruff takes milliseconds and runs while the LLM is thinking.
        static_task = asyncio.create_task(_static_issues(request, settings))
        try:
            llm = await _review_with_retries(request, provider, settings, line_count)
        except BaseException:
            static_task.cancel()
            raise
        static_issues, static_notes = await static_task

    findings = merge_findings(llm.result.findings, static_issues)
    latency_ms = int((time.perf_counter() - started) * 1000)

    # Metadata only; the source code itself is never logged.
    logger.info(
        "review ok provider=%s prompt=%s language=%s lines=%d llm_findings=%d "
        "static_findings=%d merged=%d dropped=%d attempts=%d latency_ms=%d",
        provider.name, settings.prompt_version, request.language.value, line_count,
        len(llm.result.findings), len(static_issues), len(findings), llm.dropped,
        llm.attempts, latency_ms,
    )
    return ReviewResponse(
        summary=llm.result.summary,
        findings=findings,
        limitations=[*llm.result.limitations, *static_notes],
        provider=provider.name,
        latency_ms=latency_ms,
        prompt_version=settings.prompt_version,
        attempts=llm.attempts,
        usage=llm.usage,
    )


async def _static_issues(
    request: ReviewRequest, settings: Settings
) -> tuple[list[StaticIssue], list[str]]:
    """Return (issues, limitation notes). Never raises: static analysis is a
    bonus signal, so its failure degrades the review instead of failing it."""
    if not settings.static_analysis:
        return [], []
    if request.language is not Language.python:
        return [], ["Static analysis (Ruff) supports Python only; this review is LLM-only."]
    try:
        issues = await asyncio.to_thread(run_ruff, request.code, settings.static_timeout_seconds)
    except StaticAnalysisError as exc:
        logger.warning("static analysis unavailable error=%s", exc)
        return [], ["Static analysis was unavailable for this review; findings are LLM-only."]
    if len(issues) > MAX_STATIC_FINDINGS:
        omitted = len(issues) - MAX_STATIC_FINDINGS
        return issues[:MAX_STATIC_FINDINGS], [f"{omitted} further static-analysis issue(s) omitted."]
    return issues, []


@dataclass(frozen=True)
class _LLMOutcome:
    result: ReviewResult  # grounded: every line range exists in the code
    dropped: int
    attempts: int
    usage: Usage


async def _review_with_retries(
    request: ReviewRequest, provider: LLMProvider, settings: Settings, line_count: int
) -> _LLMOutcome:
    system_prompt, base_user_prompt = build_prompts(request, settings.prompt_version)
    user_prompt = base_user_prompt
    usage = Usage()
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
    return _LLMOutcome(result=grounded, dropped=dropped, attempts=attempt, usage=usage)

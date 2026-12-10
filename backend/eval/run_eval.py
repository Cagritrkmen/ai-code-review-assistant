"""Evaluation harness: run the review pipeline on labelled cases and score it.

Usage (from backend/):
    python -m eval.run_eval                       # mock provider, prompts v1 and v2
    python -m eval.run_eval --provider ollama     # local model (needs `ollama serve`)
    python -m eval.run_eval --prompts v2 --line-tolerance 0
    python -m eval.run_eval --provider ollama --static   # LLM + Ruff merged
    python -m eval.run_eval --provider none --static     # Ruff only (no LLM)

Writes a Markdown report and raw JSON to eval/results/. Only numbers produced
by an actual run are written; nothing is estimated or extrapolated.
Case files are read as text and never imported or executed.
"""

import argparse
import asyncio
import json
import statistics
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Literal

from app.config import PromptVersion, ProviderName, Settings
from app.providers.base import LLMProvider
from app.providers.factory import create_provider
from app.providers.mock import MockProvider
from app.review_service import (
    InputTooLargeError,
    ProviderTimeoutError,
    ProviderUnavailableError,
    ReviewOutputError,
    run_review,
)
from app.schemas import Language, ReviewRequest
from eval.scoring import CaseScore, Span, compute_metrics, score_case

EVAL_DIR = Path(__file__).parent
EMPTY_LLM_RESULT = json.dumps({"summary": "static analysis only", "findings": [], "limitations": []})
PIPELINE_ERRORS = (
    InputTooLargeError,
    ProviderTimeoutError,
    ProviderUnavailableError,
    ReviewOutputError,
)


@dataclass
class CaseResult:
    case: str
    kind: str
    tp: int
    fp: int
    fn: int
    ignored_optional: int
    latency_ms: int | None
    input_tokens: int | None
    output_tokens: int | None
    attempts: int | None
    error: str | None
    predicted: list[dict] = field(default_factory=list)
    category_mismatches: list[str] = field(default_factory=list)


def _spans(items: list[dict]) -> list[Span]:
    return [Span(i["category"], i["start_line"], i["end_line"]) for i in items]


def load_cases() -> list[dict]:
    return json.loads((EVAL_DIR / "labels.json").read_text(encoding="utf-8"))["cases"]


async def evaluate_prompt(
    provider_name: ProviderName | Literal["none"],
    prompt: PromptVersion,
    line_tolerance: int,
    static: bool,
) -> list[CaseResult]:
    if provider_name == "none":
        # No LLM: the provider always answers "no findings", so only Ruff counts.
        settings = Settings(prompt_version=prompt, static_analysis=static)
        provider: LLMProvider = MockProvider([EMPTY_LLM_RESULT])
    else:
        settings = Settings(
            llm_provider=provider_name, prompt_version=prompt, static_analysis=static
        )
        provider = create_provider(settings)
    slots = asyncio.Semaphore(1)  # sequential: comparable latency numbers
    results: list[CaseResult] = []

    for case in load_cases():
        code = (EVAL_DIR / "cases" / case["file"]).read_text(encoding="utf-8")
        request = ReviewRequest(language=Language(case["language"]), code=code)
        expected = _spans(case["expected"])
        optional = _spans(case.get("optional", []))
        try:
            response = await run_review(request, provider, settings, slots)
        except PIPELINE_ERRORS as exc:
            # A failed review finds nothing: every expected issue is a FN.
            results.append(CaseResult(
                case["file"], case["kind"], 0, 0, len(expected), 0,
                None, None, None, None, type(exc).__name__,
            ))
            continue

        predicted = [
            Span(f.category.value, f.start_line, f.end_line) for f in response.findings
        ]
        score: CaseScore = score_case(predicted, expected, optional, line_tolerance)
        results.append(CaseResult(
            case=case["file"],
            kind=case["kind"],
            tp=score.tp, fp=score.fp, fn=score.fn,
            ignored_optional=score.ignored_optional,
            latency_ms=response.latency_ms,
            input_tokens=response.usage.input_tokens,
            output_tokens=response.usage.output_tokens,
            attempts=response.attempts,
            error=None,
            predicted=[asdict(p) for p in predicted],
            category_mismatches=[
                f"predicted {p.category} L{p.start_line}-{p.end_line} vs "
                f"label {lab.category} L{lab.start_line}-{lab.end_line}"
                for p, lab in score.category_mismatches
            ],
        ))
    return results


async def robustness_checks() -> list[tuple[str, bool, str]]:
    """Pipeline behaviour on misbehaving model output (canned responses)."""
    valid = json.dumps({"summary": "s", "findings": [], "limitations": []})
    out_of_range = json.dumps({
        "summary": "s", "limitations": [],
        "findings": [{
            "id": "x", "category": "bug", "severity": "low", "start_line": 99,
            "end_line": 99, "title": "t", "explanation": "e", "suggestion": "s",
            "confidence": 0.5,
        }],
    })
    request = ReviewRequest(language=Language.python, code="x = 1\ny = 2")
    # LLM-output checks only: static analysis would add its own findings.
    settings = Settings(llm_max_retries=1, static_analysis=False)
    checks: list[tuple[str, bool, str]] = []

    async def run(canned: list[str]):
        return await run_review(request, MockProvider(canned), settings, asyncio.Semaphore(1))

    try:
        await run(["{not json"])
        checks.append(("malformed JSON -> explicit error", False, "no error raised"))
    except ReviewOutputError:
        checks.append(("malformed JSON -> explicit error", True, "ReviewOutputError after retry"))

    response = await run(["garbage", valid])
    checks.append(("malformed then valid -> recovered by retry", response.attempts == 2,
                   f"attempts={response.attempts}"))

    response = await run([out_of_range])
    ok = not response.findings and any("outside" in n for n in response.limitations)
    checks.append(("line 99 in 2-line file -> finding dropped and disclosed", ok,
                   f"findings={len(response.findings)}"))

    response = await run(["```json\n" + valid + "\n```"])
    checks.append(("markdown-fenced JSON -> parsed", response.attempts == 1,
                   f"attempts={response.attempts}"))
    return checks


def _fmt(value: float | None) -> str:
    return "n/a" if value is None else f"{value:.2f}"


def _summary_row(prompt: str, results: list[CaseResult]) -> str:
    tp, fp, fn = (sum(getattr(r, k) for r in results) for k in ("tp", "fp", "fn"))
    m = compute_metrics(tp, fp, fn)
    latencies = [r.latency_ms for r in results if r.latency_ms is not None]
    tokens_in = [r.input_tokens for r in results if r.input_tokens is not None]
    tokens_out = [r.output_tokens for r in results if r.output_tokens is not None]
    clean_fp = sum(r.fp for r in results if r.kind == "clean")
    errors = sum(1 for r in results if r.error)
    median = f"{statistics.median(latencies):.0f}" if latencies else "n/a"
    worst = f"{max(latencies)}" if latencies else "n/a"
    tokens = f"{sum(tokens_in)} / {sum(tokens_out)}" if tokens_in else "not reported"
    return (
        f"| {prompt} | {tp} | {fp} | {fn} | {_fmt(m.precision)} | {_fmt(m.recall)} | "
        f"{_fmt(m.f1)} | {clean_fp} | {errors} | {median} | {worst} | {tokens} |"
    )


def build_report(
    provider_name: str,
    model: str | None,
    static: bool,
    line_tolerance: int,
    by_prompt: dict[str, list[CaseResult]],
    checks: list[tuple[str, bool, str]],
) -> str:
    cases = load_cases()
    kinds = {k: sum(1 for c in cases if c["kind"] == k) for k in ("bug", "clean", "injection")}
    lines = [
        "# Evaluation report",
        "",
        f"- Date: {datetime.now().isoformat(timespec='seconds')}",
        f"- Provider: `{provider_name}`" + (f" (model `{model}`)" if model else ""),
        "- Static analysis: " + ("Ruff merged with provider findings (Python cases only)"
                                 if static else "off"),
        f"- Cases: {len(cases)} ({kinds['bug']} bug, {kinds['clean']} clean, "
        f"{kinds['injection']} injection); labelled issues: "
        f"{sum(len(c['expected']) for c in cases)}",
        f"- Matching: same category and line overlap, tolerance ±{line_tolerance} line(s); "
        "one-to-one; optional labels ignored.",
        "",
    ]
    if provider_name == "mock":
        lines += [
            "> **Mock provider:** findings come from regex rules and the prompt is ignored, so "
            "v1 and v2 are expected to score identically. These numbers measure the harness "
            "and the mock, not an LLM.",
            "",
        ]
    lines += [
        "## Summary",
        "",
        "| Prompt | TP | FP | FN | Precision | Recall | F1 | FP on clean | Errors | "
        "Median ms | Max ms | Tokens in/out |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|",
        *(_summary_row(p, r) for p, r in by_prompt.items()),
        "",
    ]
    for prompt, results in by_prompt.items():
        lines += [
            f"## Per case — prompt {prompt}",
            "",
            "| Case | Kind | TP | FP | FN | Optional hit | Attempts | Error |",
            "|---|---|---|---|---|---|---|---|",
        ]
        for r in results:
            lines.append(
                f"| {r.case} | {r.kind} | {r.tp} | {r.fp} | {r.fn} | {r.ignored_optional} | "
                f"{r.attempts or '-'} | {r.error or ''} |"
            )
        mismatches = [(r.case, m) for r in results for m in r.category_mismatches]
        lines += ["", "Category mismatches at a labelled location (adjudicate manually):", ""]
        lines += [f"- {case}: {m}" for case, m in mismatches] or ["- none"]
        lines.append("")
    lines += ["## Robustness (canned model outputs)", "", "| Check | Result | Detail |",
              "|---|---|---|"]
    lines += [f"| {name} | {'pass' if ok else 'FAIL'} | {detail} |" for name, ok, detail in checks]
    lines.append("")
    return "\n".join(lines)


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--provider", choices=["mock", "ollama", "none"], default="mock",
                        help="'none' = no LLM; use with --static to score Ruff alone")
    parser.add_argument("--static", action="store_true",
                        help="merge Ruff static analysis into the findings")
    parser.add_argument("--prompts", nargs="+", choices=["v1", "v2"], default=["v1", "v2"])
    parser.add_argument("--line-tolerance", type=int, default=1)
    parser.add_argument("--out", type=Path, default=EVAL_DIR / "results")
    args = parser.parse_args()

    if args.provider == "none":
        args.prompts = args.prompts[:1]  # the prompt is never sent anywhere
    by_prompt = {
        p: await evaluate_prompt(args.provider, p, args.line_tolerance, args.static)
        for p in args.prompts
    }
    checks = await robustness_checks()
    model = Settings().ollama_model if args.provider == "ollama" else None
    report = build_report(
        args.provider, model, args.static, args.line_tolerance, by_prompt, checks
    )

    args.out.mkdir(parents=True, exist_ok=True)
    suffix = "+ruff" if args.static else ""
    stem = (f"{args.provider}{suffix}_{'-'.join(args.prompts)}_"
            f"{datetime.now():%Y%m%d-%H%M%S}")
    (args.out / f"{stem}.md").write_text(report, encoding="utf-8")
    raw = {p: [asdict(r) for r in rs] for p, rs in by_prompt.items()}
    (args.out / f"{stem}.json").write_text(json.dumps(raw, indent=2), encoding="utf-8")
    print(report)
    print(f"Saved eval/results/{stem}.md")


if __name__ == "__main__":
    asyncio.run(main())

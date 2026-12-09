"""Deterministic mock provider: no network, no cost, no credentials.

It behaves like a real provider from the pipeline's point of view:
it receives the same prompts and returns a raw JSON *string*. Findings come
from a few simple regex rules so the UI and tests get realistic data.
This is NOT real code review.
"""

import asyncio
import json
import re
from dataclasses import dataclass

from app.providers.base import LLMProvider, ProviderResponse

_NUMBERED_LINE = re.compile(r"^\s*(\d+)\| ?(.*)$")
_CODE_BLOCK = re.compile(r"<code>\n(.*)\n</code>", re.DOTALL)
_LANGUAGE = re.compile(r"^Language: (\w+)$", re.MULTILINE)


@dataclass(frozen=True)
class _Rule:
    languages: frozenset[str]
    pattern: re.Pattern[str]
    category: str
    severity: str
    confidence: float
    title: str
    explanation: str
    suggestion: str


_ALL = frozenset({"python", "javascript", "typescript"})
_JS = frozenset({"javascript", "typescript"})

_RULES: tuple[_Rule, ...] = (
    _Rule(
        _ALL, re.compile(r"\beval\s*\("), "security", "high", 0.9,
        "Use of eval()",
        "eval() executes arbitrary code; untrusted input can lead to code injection.",
        "Parse data explicitly (e.g. json / ast.literal_eval) instead of eval().",
    ),
    _Rule(
        frozenset({"python"}), re.compile(r"\bexec\s*\("), "security", "high", 0.8,
        "Use of exec()",
        "exec() runs arbitrary Python code and is dangerous with external input.",
        "Replace exec() with explicit, limited logic.",
    ),
    _Rule(
        _ALL,
        re.compile(r"""(?i)\b(password|passwd|secret|api_?key|token)\b\s*[:=]\s*["'][^"']+["']"""),
        "security", "high", 0.7,
        "Possible hardcoded secret",
        "A credential-like value appears to be hardcoded in source code.",
        "Load secrets from environment variables or a secret manager.",
    ),
    _Rule(
        frozenset({"python"}), re.compile(r"^\s*except\s*:"), "bug", "medium", 0.8,
        "Bare except clause",
        "A bare except also catches KeyboardInterrupt and SystemExit and hides bugs.",
        "Catch specific exceptions, e.g. `except ValueError:`.",
    ),
    _Rule(
        _JS, re.compile(r"[^=!<>]==[^=]"), "bug", "low", 0.6,
        "Loose equality (==)",
        "== performs type coercion, which can produce surprising results.",
        "Use strict equality (===).",
    ),
    _Rule(
        _JS, re.compile(r"\bvar\s+\w"), "maintainability", "low", 0.9,
        "Use of var",
        "var is function-scoped and hoisted, which can cause subtle bugs.",
        "Use const, or let if the variable is reassigned.",
    ),
)


class MockProvider(LLMProvider):
    name = "mock"
    external = False

    def __init__(
        self, canned_responses: list[str] | None = None, delay_seconds: float = 0.0
    ) -> None:
        # Tests can inject raw outputs (even malformed JSON) to exercise the
        # validation and retry paths exactly like a misbehaving real model.
        # Each call returns the next canned response; the last one repeats.
        self._canned = canned_responses
        self._delay = delay_seconds
        self.calls: list[tuple[str, str]] = []

    async def complete(self, system_prompt: str, user_prompt: str) -> ProviderResponse:
        self.calls.append((system_prompt, user_prompt))
        if self._delay:
            await asyncio.sleep(self._delay)
        if self._canned:
            index = min(len(self.calls), len(self._canned)) - 1
            return ProviderResponse(text=self._canned[index])
        return ProviderResponse(text=json.dumps(self._review(user_prompt)))

    def _review(self, user_prompt: str) -> dict:
        language_match = _LANGUAGE.search(user_prompt)
        code_match = _CODE_BLOCK.search(user_prompt)
        language = language_match.group(1) if language_match else ""
        numbered = code_match.group(1) if code_match else ""

        findings: list[dict] = []
        for raw_line in numbered.split("\n"):
            line_match = _NUMBERED_LINE.match(raw_line)
            if not line_match:
                continue
            line_no, text = int(line_match.group(1)), line_match.group(2)
            for rule in _RULES:
                if language in rule.languages and rule.pattern.search(text):
                    findings.append(
                        {
                            "id": f"F{len(findings) + 1}",
                            "category": rule.category,
                            "severity": rule.severity,
                            "start_line": line_no,
                            "end_line": line_no,
                            "title": rule.title,
                            "explanation": rule.explanation,
                            "suggestion": rule.suggestion,
                            "confidence": rule.confidence,
                        }
                    )

        count = len(findings)
        summary = (
            f"Mock review found {count} potential issue(s)."
            if count
            else "Mock review found no issues matching its rules."
        )
        return {
            "summary": summary,
            "findings": findings[:50],
            "limitations": [
                "Mock provider: findings come from simple pattern rules, not an LLM.",
            ],
        }

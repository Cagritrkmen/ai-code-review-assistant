"""Deterministic static analysis with Ruff (Python only).

Submitted code is untrusted. Ruff only *parses* it (builds an AST) and
never imports or executes it. The call is locked down further:

- code goes in on stdin, so nothing is written to disk
- `--isolated` ignores every pyproject/ruff.toml, so we choose the rules
- `--ignore-noqa` stops `# noqa` comments in the submitted code from
  silencing findings (the static-analysis version of prompt injection)
- argument list with no shell, a hard timeout, and no network access needed
"""

import json
import os
import shutil
import subprocess
from dataclasses import dataclass

from app.schemas import Category, Severity

# Rule families: flake8-bandit (security), flake8-bugbear, bare except,
# pyflakes (undefined names, unused imports...), perflint.
SELECTED_RULES = "S,B,E722,F,PERF"

# Exact rule -> (category, severity). Anything not listed uses the prefix default.
_RULES: dict[str, tuple[Category, Severity]] = {
    "S307": (Category.security, Severity.high),      # eval()
    "S102": (Category.security, Severity.high),      # exec()
    "S602": (Category.security, Severity.high),      # subprocess with shell=True
    "S605": (Category.security, Severity.high),      # os.system-like shell call
    "S608": (Category.security, Severity.high),      # SQL built from strings
    "S105": (Category.security, Severity.high),      # hardcoded password/token
    "S106": (Category.security, Severity.high),
    "S301": (Category.security, Severity.high),      # pickle loads
    "S101": (Category.maintainability, Severity.low),  # assert used
    "E722": (Category.bug, Severity.medium),         # bare except
    "F821": (Category.bug, Severity.high),           # undefined name
    "F401": (Category.maintainability, Severity.low),  # unused import
    "F841": (Category.maintainability, Severity.low),  # unused variable
    "invalid-syntax": (Category.bug, Severity.high),
}
_PREFIXES: list[tuple[str, Category, Severity]] = [
    ("PERF", Category.performance, Severity.low),
    ("S", Category.security, Severity.medium),
    ("B", Category.bug, Severity.medium),
    ("F", Category.bug, Severity.medium),
]


class StaticAnalysisError(Exception):
    """Ruff is missing, timed out or produced unexpected output."""


@dataclass(frozen=True)
class StaticIssue:
    rule_id: str
    message: str
    start_line: int
    end_line: int
    category: Category
    severity: Severity
    docs_url: str | None = None
    fix_hint: str | None = None


def classify(rule_id: str) -> tuple[Category, Severity]:
    if rule_id in _RULES:
        return _RULES[rule_id]
    for prefix, category, severity in _PREFIXES:
        if rule_id.startswith(prefix):
            return category, severity
    return Category.maintainability, Severity.low


def find_ruff() -> str:
    try:
        from ruff.__main__ import find_ruff_bin

        return os.fsdecode(find_ruff_bin())
    except (ImportError, FileNotFoundError):
        path = shutil.which("ruff")
        if path is None:
            raise StaticAnalysisError("ruff is not installed") from None
        return path


def parse_ruff_output(raw: str) -> list[StaticIssue]:
    try:
        items = json.loads(raw or "[]")
        issues = []
        for item in items:
            rule_id = item.get("code") or "invalid-syntax"
            start = int(item["location"]["row"])
            end = int((item.get("end_location") or item["location"])["row"])
            # Ruff reports an end at the start of the next line for some rules.
            end = max(start, end)
            category, severity = classify(rule_id)
            fix = item.get("fix") or {}
            issues.append(
                StaticIssue(
                    rule_id=rule_id,
                    message=str(item.get("message", rule_id)),
                    start_line=max(1, start),
                    end_line=max(1, end),
                    category=category,
                    severity=severity,
                    docs_url=item.get("url"),
                    fix_hint=fix.get("message") if isinstance(fix, dict) else None,
                )
            )
        return issues
    except (ValueError, KeyError, TypeError) as exc:
        raise StaticAnalysisError("unexpected ruff output") from exc


def run_ruff(code: str, timeout_seconds: float) -> list[StaticIssue]:
    """Lint `code` and return issues. Blocking: call via asyncio.to_thread."""
    command = [
        find_ruff(),
        "check",
        "--isolated",
        "--ignore-noqa",
        "--no-cache",
        "--select", SELECTED_RULES,
        "--output-format", "json",
        "--stdin-filename", "snippet.py",
        "-",
    ]
    try:
        completed = subprocess.run(  # noqa: S603 - fixed argv, no shell, code on stdin
            command,
            input=code,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=timeout_seconds,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise StaticAnalysisError("ruff timed out") from exc
    except OSError as exc:
        raise StaticAnalysisError("ruff could not be started") from exc

    # Exit codes: 0 = clean, 1 = issues found, anything else = ruff failed.
    if completed.returncode not in (0, 1):
        raise StaticAnalysisError(f"ruff failed with exit code {completed.returncode}")
    return parse_ruff_output(completed.stdout)

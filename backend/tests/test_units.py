"""Unit tests: schemas, line numbering, mock provider rules."""

import asyncio
import json

import pytest
from pydantic import ValidationError

from app.prompts import build_prompts, number_lines, split_lines
from app.providers.mock import MockProvider
from app.schemas import Finding, Language, ReviewRequest


def _finding(**overrides: object) -> dict:
    base = {
        "id": "F1", "category": "bug", "severity": "low", "start_line": 2, "end_line": 4,
        "title": "t", "explanation": "e", "suggestion": "s", "confidence": 0.5,
    }
    return base | overrides


def _review(language: str, code: str) -> list[dict]:
    _, user_prompt = build_prompts(ReviewRequest(language=Language(language), code=code))
    raw = asyncio.run(MockProvider().complete("", user_prompt))
    return json.loads(raw)["findings"]


# ---------------------------------------------------------------- schemas


def test_finding_valid() -> None:
    assert Finding.model_validate(_finding()).end_line == 4


@pytest.mark.parametrize(
    "overrides",
    [
        {"start_line": 5, "end_line": 2},  # inverted range
        {"start_line": 0},  # lines are 1-based
        {"confidence": 1.5},  # out of [0, 1]
        {"severity": "urgent"},  # not in enum
        {"category": "vibes"},  # not in enum
    ],
)
def test_finding_rejects_invalid(overrides: dict) -> None:
    with pytest.raises(ValidationError):
        Finding.model_validate(_finding(**overrides))


# ---------------------------------------------------------------- line numbering


def test_split_lines_handles_all_newline_styles() -> None:
    assert split_lines("a\r\nb\rc\nd") == ["a", "b", "c", "d"]


def test_split_lines_does_not_split_on_form_feed() -> None:
    # str.splitlines() would split here and shift every later line number.
    assert split_lines("a\fb\nc") == ["a\fb", "c"]


def test_number_lines_format() -> None:
    assert number_lines("x = 1\ny = 2") == "   1| x = 1\n   2| y = 2"


# ---------------------------------------------------------------- mock provider


def test_mock_reports_correct_line_numbers() -> None:
    findings = _review("python", "import os\n\ntry:\n    pass\nexcept:\n    pass\n")
    assert [(f["title"], f["start_line"]) for f in findings] == [("Bare except clause", 5)]


def test_mock_js_rules_are_language_specific() -> None:
    code = "var a = 1;\nif (a == '1') {}\n"
    js_titles = {f["title"] for f in _review("javascript", code)}
    assert js_titles == {"Use of var", "Loose equality (==)"}
    # The same text as Python must not trigger JS-only rules.
    assert _review("python", "if a == 1:\n    pass\n") == []


def test_mock_strict_equality_not_flagged() -> None:
    assert _review("typescript", "if (a === b) {}\n") == []

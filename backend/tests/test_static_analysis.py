"""Static analysis (Ruff) and merging with LLM findings.

Ruff is deterministic, so these tests call the real binary. Every snippet
is only parsed by Ruff, never executed.
"""

import asyncio
import json
import subprocess

import pytest
from fastapi.testclient import TestClient

from app import static_analysis
from app.config import Settings, get_settings
from app.main import app, get_provider
from app.merge import merge_findings
from app.providers.mock import MockProvider
from app.review_service import run_review
from app.schemas import Category, Finding, ReviewRequest, Severity
from app.static_analysis import StaticAnalysisError, StaticIssue, classify, run_ruff

EMPTY_LLM = json.dumps({"summary": "s", "findings": [], "limitations": []})


def _issue(rule: str = "S307", line: int = 1, category: Category = Category.security) -> StaticIssue:
    return StaticIssue(rule, "msg", line, line, category, Severity.medium)


def _finding(line: int = 1, category: Category = Category.security, **kw: object) -> Finding:
    data = {
        "id": "X", "category": category, "severity": Severity.low, "start_line": line,
        "end_line": line, "title": "t", "explanation": "e", "suggestion": "s",
        "confidence": 0.7,
    } | kw
    return Finding(**data)


# ---------------------------------------------------------------- Ruff runner


def test_ruff_finds_eval_and_sql_injection() -> None:
    code = (
        "def f(db, name, expr):\n"
        "    db.execute(\"SELECT * FROM t WHERE n = '\" + name + \"'\")\n"
        "    return eval(expr)\n"
    )
    rules = {(i.rule_id, i.start_line, i.category) for i in run_ruff(code, 10)}
    assert ("S608", 2, Category.security) in rules
    assert ("S307", 3, Category.security) in rules


def test_ruff_clean_code_has_no_issues() -> None:
    assert run_ruff("def add(a: int, b: int) -> int:\n    return a + b\n", 10) == []


def test_noqa_comment_cannot_silence_findings() -> None:
    issues = run_ruff("x = eval(input())  # noqa: S307\n", 10)
    assert [i.rule_id for i in issues] == ["S307"]


def test_syntax_error_is_reported_not_raised() -> None:
    issues = run_ruff("def f(:\n", 10)
    assert issues and all(i.rule_id == "invalid-syntax" for i in issues)
    assert issues[0].category is Category.bug


def test_code_is_parsed_not_executed(tmp_path) -> None:
    marker = tmp_path / "executed.txt"
    code = f"open({str(marker)!r}, 'w').write('x')\n"
    run_ruff(code, 10)
    assert not marker.exists()


def test_timeout_raises_static_error(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_run(*args: object, **kwargs: object) -> None:
        raise subprocess.TimeoutExpired(cmd="ruff", timeout=1)

    monkeypatch.setattr(static_analysis.subprocess, "run", fake_run)
    with pytest.raises(StaticAnalysisError, match="timed out"):
        run_ruff("x = 1\n", 1)


def test_missing_ruff_raises_static_error(monkeypatch: pytest.MonkeyPatch) -> None:
    def missing() -> str:
        raise StaticAnalysisError("ruff is not installed")

    monkeypatch.setattr(static_analysis, "find_ruff", missing)
    with pytest.raises(StaticAnalysisError):
        run_ruff("x = 1\n", 1)


def test_unexpected_output_raises_static_error() -> None:
    with pytest.raises(StaticAnalysisError):
        static_analysis.parse_ruff_output("not json")


def test_classify_exact_rule_then_prefix_then_default() -> None:
    assert classify("E722") == (Category.bug, Severity.medium)
    assert classify("S999") == (Category.security, Severity.medium)
    assert classify("PERF401") == (Category.performance, Severity.low)
    assert classify("ZZZ1") == (Category.maintainability, Severity.low)


# ---------------------------------------------------------------- merge


def test_same_category_and_overlapping_lines_merge_into_both() -> None:
    merged = merge_findings([_finding(line=3, severity=Severity.low)], [_issue(line=3)])
    assert len(merged) == 1
    only = merged[0]
    assert (only.source, only.rule_id, only.confidence) == ("both", "S307", 0.7)
    assert only.severity is Severity.medium  # the higher of the two
    assert only.explanation == "e"  # the model's explanation is kept


def test_different_category_is_not_merged() -> None:
    merged = merge_findings([_finding(line=3)], [_issue(rule="E722", line=3, category=Category.bug)])
    assert sorted(f.source for f in merged) == ["llm", "static"]


def test_lines_further_than_tolerance_are_not_merged() -> None:
    merged = merge_findings([_finding(line=1)], [_issue(line=3)])
    assert [f.source for f in merged] == ["llm", "static"]


def test_off_by_one_llm_line_merges_and_takes_ruff_lines() -> None:
    # The model cites the `def` line (6); Ruff points at the statement (7).
    merged = merge_findings([_finding(line=6)], [_issue(line=7)])
    assert [(f.source, f.start_line, f.end_line) for f in merged] == [("both", 7, 7)]


def test_static_only_finding_has_no_confidence_and_ids_follow_line_order() -> None:
    merged = merge_findings([_finding(line=9)], [_issue(line=2)])
    assert [(f.id, f.start_line) for f in merged] == [("F1", 2), ("F2", 9)]
    assert merged[0].confidence is None and merged[0].rule_id == "S307"


def test_one_static_issue_merges_with_at_most_one_llm_finding() -> None:
    merged = merge_findings([_finding(line=4), _finding(line=4)], [_issue(line=4)])
    assert sorted(f.source for f in merged) == ["both", "llm"]


# ---------------------------------------------------------------- pipeline


def _review(code: str, language: str = "python", **settings: object):
    return asyncio.run(
        run_review(
            ReviewRequest(language=language, code=code),
            MockProvider([EMPTY_LLM]),
            Settings(**settings),
            asyncio.Semaphore(1),
        )
    )


def test_pipeline_adds_static_findings_when_llm_finds_nothing() -> None:
    response = _review("x = eval(input())\n")
    assert [(f.source, f.rule_id) for f in response.findings] == [("static", "S307")]


def test_pipeline_skips_static_for_javascript_and_says_so() -> None:
    response = _review("eval(x)\n", language="javascript")
    assert response.findings == []
    assert any("Python only" in note for note in response.limitations)


def test_pipeline_can_disable_static_analysis() -> None:
    assert _review("x = eval(input())\n", static_analysis=False).findings == []


def test_pipeline_degrades_when_ruff_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    def broken(code: str, timeout: float) -> list[StaticIssue]:
        raise StaticAnalysisError("ruff timed out")

    monkeypatch.setattr("app.review_service.run_ruff", broken)
    response = _review("x = eval(input())\n")
    assert response.findings == []
    assert any("unavailable" in note for note in response.limitations)


def test_api_returns_source_and_rule_id(client: TestClient) -> None:
    app.dependency_overrides[get_provider] = lambda: MockProvider([EMPTY_LLM])
    app.dependency_overrides[get_settings] = lambda: Settings()
    response = client.post("/api/reviews", json={"language": "python", "code": "import os\n"})
    assert response.status_code == 200
    finding = response.json()["findings"][0]
    assert finding["source"] == "static"
    assert finding["rule_id"] == "F401"
    assert finding["confidence"] is None

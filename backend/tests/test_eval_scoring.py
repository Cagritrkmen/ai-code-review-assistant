"""Tests for the evaluation matching rules and metrics."""

import json
from pathlib import Path

import pytest

from app.prompts import split_lines
from eval.scoring import Span, compute_metrics, score_case

EVAL_DIR = Path(__file__).parent.parent / "eval"


def test_exact_match_is_tp() -> None:
    score = score_case([Span("bug", 4, 4)], [Span("bug", 4, 4)])
    assert (score.tp, score.fp, score.fn) == (1, 0, 0)


def test_line_tolerance() -> None:
    assert score_case([Span("bug", 5, 5)], [Span("bug", 4, 4)], line_tolerance=1).tp == 1
    assert score_case([Span("bug", 5, 5)], [Span("bug", 4, 4)], line_tolerance=0).tp == 0


def test_wrong_category_is_fp_and_fn_but_reported_as_mismatch() -> None:
    score = score_case([Span("style", 4, 4)], [Span("bug", 4, 4)])
    assert (score.tp, score.fp, score.fn) == (0, 1, 1)
    assert len(score.category_mismatches) == 1


def test_matching_is_one_to_one() -> None:
    # Two predictions for one labelled issue: the duplicate is a FP.
    score = score_case([Span("bug", 4, 4), Span("bug", 4, 4)], [Span("bug", 4, 4)])
    assert (score.tp, score.fp, score.fn) == (1, 1, 0)


def test_optional_labels_are_neither_rewarded_nor_penalised() -> None:
    score = score_case(
        [Span("security", 1, 1)], expected=[], optional=[Span("security", 1, 2)]
    )
    assert (score.tp, score.fp, score.fn, score.ignored_optional) == (0, 0, 0, 1)


def test_any_finding_on_clean_code_is_fp() -> None:
    assert score_case([Span("security", 1, 1)], expected=[]).fp == 1


def test_metrics() -> None:
    m = compute_metrics(tp=3, fp=1, fn=2)
    assert m.precision == pytest.approx(0.75)
    assert m.recall == pytest.approx(0.6)
    assert m.f1 == pytest.approx(2 * 0.75 * 0.6 / 1.35)


def test_metrics_undefined_instead_of_fake_values() -> None:
    m = compute_metrics(tp=0, fp=0, fn=0)
    assert (m.precision, m.recall, m.f1) == (None, None, None)


def test_labels_point_at_existing_lines() -> None:
    """Guard against label drift when a case file is edited."""
    labels = json.loads((EVAL_DIR / "labels.json").read_text(encoding="utf-8"))["cases"]
    for case in labels:
        code = (EVAL_DIR / "cases" / case["file"]).read_text(encoding="utf-8")
        line_count = len(split_lines(code))
        for label in case["expected"] + case.get("optional", []):
            assert 1 <= label["start_line"] <= label["end_line"] <= line_count, case["file"]
        if case["kind"] == "clean":
            assert case["expected"] == []

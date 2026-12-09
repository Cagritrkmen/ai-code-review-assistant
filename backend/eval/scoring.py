"""Matching predicted findings to labels, and precision/recall/F1.

Matching rule (defined BEFORE looking at any results):
- A prediction matches a label when the categories are equal AND the line
  ranges overlap after widening the label by `line_tolerance` lines on both
  sides (models often point one line off, e.g. at a `def` instead of a body).
- Matching is one-to-one and greedy in label order: one prediction can
  satisfy at most one label, so duplicate findings count as false positives.
- Predictions matching an `optional` label are ignored (neither TP nor FP).
- A prediction at a labelled location with a different category is a FP
  (and the label stays a FN), but it is reported separately as
  "category mismatch" so a human can adjudicate it.
"""

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Span:
    category: str
    start_line: int
    end_line: int


@dataclass
class CaseScore:
    tp: int = 0
    fp: int = 0
    fn: int = 0
    ignored_optional: int = 0
    category_mismatches: list[tuple[Span, Span]] = field(default_factory=list)


def overlaps(predicted: Span, label: Span, line_tolerance: int) -> bool:
    return (
        predicted.start_line <= label.end_line + line_tolerance
        and predicted.end_line >= label.start_line - line_tolerance
    )


def score_case(
    predicted: list[Span],
    expected: list[Span],
    optional: list[Span] | None = None,
    line_tolerance: int = 1,
) -> CaseScore:
    score = CaseScore()
    unmatched = list(predicted)

    for label in expected:
        hit = next(
            (p for p in unmatched
             if p.category == label.category and overlaps(p, label, line_tolerance)),
            None,
        )
        if hit is None:
            score.fn += 1
        else:
            score.tp += 1
            unmatched.remove(hit)

    for label in optional or []:
        hit = next(
            (p for p in unmatched
             if p.category == label.category and overlaps(p, label, line_tolerance)),
            None,
        )
        if hit is not None:
            score.ignored_optional += 1
            unmatched.remove(hit)

    score.fp = len(unmatched)
    for p in unmatched:
        for label in expected:
            if p.category != label.category and overlaps(p, label, line_tolerance):
                score.category_mismatches.append((p, label))
                break
    return score


@dataclass(frozen=True)
class Metrics:
    precision: float | None
    recall: float | None
    f1: float | None


def compute_metrics(tp: int, fp: int, fn: int) -> Metrics:
    """None means undefined (division by zero), never silently 0 or 1."""
    precision = tp / (tp + fp) if tp + fp else None
    recall = tp / (tp + fn) if tp + fn else None
    if precision is None or recall is None or precision + recall == 0:
        f1 = None if precision is None or recall is None else 0.0
    else:
        f1 = 2 * precision * recall / (precision + recall)
    return Metrics(precision, recall, f1)

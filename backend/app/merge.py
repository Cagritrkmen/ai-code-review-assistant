"""Merge LLM findings with static-analysis issues.

Rule: an LLM finding and a static issue describe the same problem when they
have the same category and their line ranges overlap within ±1 line (LLMs
often cite the `def` line instead of the statement; the eval matching rule
uses the same tolerance). The two then become one finding with
source="both": the model's explanation, Ruff's rule id and Ruff's exact
line range, since the deterministic tool is the more precise of the two.
Everything else is kept and tagged with its source. Nothing is dropped here.
"""

from app.schemas import Finding, ReviewedFinding, Severity
from app.static_analysis import StaticIssue

_SEVERITY_ORDER = list(Severity)
LINE_TOLERANCE = 1


def _max_severity(a: Severity, b: Severity) -> Severity:
    return max(a, b, key=_SEVERITY_ORDER.index)


def _overlaps(finding: Finding, issue: StaticIssue, tolerance: int = LINE_TOLERANCE) -> bool:
    return (
        finding.start_line <= issue.end_line + tolerance
        and issue.start_line <= finding.end_line + tolerance
    )


def static_to_finding(issue: StaticIssue) -> ReviewedFinding:
    explanation = f"Ruff rule {issue.rule_id}: {issue.message}"
    if issue.docs_url:
        explanation += f"\nRule documentation: {issue.docs_url}"
    return ReviewedFinding(
        id="S",  # renumbered by merge_findings
        category=issue.category,
        severity=issue.severity,
        start_line=issue.start_line,
        end_line=issue.end_line,
        title=issue.message[:200],
        explanation=explanation,
        suggestion=issue.fix_hint or "See the rule documentation for the recommended fix.",
        confidence=None,
        source="static",
        rule_id=issue.rule_id,
    )


def merge_findings(llm: list[Finding], static: list[StaticIssue]) -> list[ReviewedFinding]:
    unmatched = list(static)
    merged: list[ReviewedFinding] = []

    for finding in llm:
        match = next(
            (s for s in unmatched if s.category == finding.category and _overlaps(finding, s)),
            None,
        )
        if match is None:
            merged.append(ReviewedFinding(**finding.model_dump(), source="llm"))
            continue
        unmatched.remove(match)
        data = finding.model_dump()
        data["severity"] = _max_severity(finding.severity, match.severity)
        data["start_line"], data["end_line"] = match.start_line, match.end_line
        merged.append(ReviewedFinding(**data, source="both", rule_id=match.rule_id))

    merged.extend(static_to_finding(issue) for issue in unmatched)
    # Sorted by position so the panel reads top-to-bottom like the code.
    merged.sort(key=lambda f: (f.start_line, f.end_line))
    return [f.model_copy(update={"id": f"F{i}"}) for i, f in enumerate(merged, start=1)]

"""Turn raw model text into a trusted ReviewResult.

Steps:
1. extract_json   - tolerate common wrapping (markdown fences, chatter).
2. parse_review   - JSON + Pydantic schema validation.
3. ground_findings - drop findings whose lines do not exist in the code
                     (a typical hallucination) and renumber ids.
"""

import json

from pydantic import ValidationError

from app.schemas import ReviewResult


class OutputValidationError(Exception):
    """Raw model output could not be turned into a valid ReviewResult.

    `summary` is safe to log and to send back to the model: it contains
    field paths and error messages only, never the raw output.
    """

    def __init__(self, summary: str) -> None:
        super().__init__(summary)
        self.summary = summary


def extract_json(raw: str) -> str:
    """Return the outermost {...} block of the text, or the text itself."""
    text = raw.strip()
    start, end = text.find("{"), text.rfind("}")
    if start != -1 and end > start:
        return text[start : end + 1]
    return text


def parse_review(raw: str) -> ReviewResult:
    candidate = extract_json(raw)
    try:
        data = json.loads(candidate)
    except json.JSONDecodeError as exc:
        raise OutputValidationError(f"invalid JSON: {exc.msg} at position {exc.pos}") from exc
    try:
        return ReviewResult.model_validate(data)
    except ValidationError as exc:
        lines = [
            f"- {'.'.join(str(part) for part in err['loc']) or '<root>'}: {err['msg']}"
            for err in exc.errors(include_input=False, include_url=False)[:10]
        ]
        raise OutputValidationError("schema errors:\n" + "\n".join(lines)) from exc


def ground_findings(result: ReviewResult, line_count: int) -> tuple[ReviewResult, int]:
    """Keep only findings inside [1, line_count]; return (result, dropped).

    We drop individual bad findings instead of rejecting the whole review:
    one hallucinated line number should not hide other valid findings. The
    drop is reported to the user under `limitations`, never hidden.
    """
    kept = [f for f in result.findings if f.end_line <= line_count]
    dropped = len(result.findings) - len(kept)
    # Model-provided ids may collide; ids only need to be unique and stable.
    renumbered = [f.model_copy(update={"id": f"F{i}"}) for i, f in enumerate(kept, start=1)]
    limitations = list(result.limitations)
    if dropped:
        limitations.append(
            f"{dropped} finding(s) referenced lines outside the submitted code "
            "and were removed."
        )
    return result.model_copy(update={"findings": renumbered, "limitations": limitations}), dropped

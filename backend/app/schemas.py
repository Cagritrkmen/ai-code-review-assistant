"""Pydantic models: the API contract and the expected LLM output shape.

Two different trust levels:
- ReviewRequest comes from the browser  -> validate strictly, reject extras.
- ReviewResult comes from the LLM        -> the least trusted source; every
  field is type-checked and range-checked before it reaches the user.
"""

from enum import Enum
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class Language(str, Enum):
    python = "python"
    javascript = "javascript"
    typescript = "typescript"


class Focus(str, Enum):
    """Fixed choices instead of free text: free text would be another
    channel for prompt injection into the system instructions."""

    security = "security"
    bugs = "bugs"
    performance = "performance"
    readability = "readability"


class Severity(str, Enum):
    info = "info"
    low = "low"
    medium = "medium"
    high = "high"
    critical = "critical"


class Category(str, Enum):
    bug = "bug"
    security = "security"
    performance = "performance"
    maintainability = "maintainability"
    style = "style"


# ---------------------------------------------------------------- request


class ReviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    language: Language
    code: str = Field(min_length=1)
    focus: Focus | None = None

    @field_validator("code")
    @classmethod
    def code_must_not_be_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("code must not be empty or whitespace only")
        return value


# ---------------------------------------------------------------- LLM output


class Finding(BaseModel):
    id: str = Field(min_length=1, max_length=40)
    category: Category
    severity: Severity
    start_line: int = Field(ge=1)
    end_line: int = Field(ge=1)
    title: str = Field(min_length=1, max_length=200)
    explanation: str = Field(min_length=1, max_length=4_000)
    suggestion: str = Field(min_length=1, max_length=4_000)
    # Model-reported, NOT a calibrated probability.
    confidence: float = Field(ge=0.0, le=1.0)

    @model_validator(mode="after")
    def start_before_end(self) -> Self:
        if self.start_line > self.end_line:
            raise ValueError("start_line must be <= end_line")
        return self


class ReviewResult(BaseModel):
    """The shape we require the provider (mock or LLM) to return as JSON."""

    summary: str = Field(min_length=1, max_length=2_000)
    findings: list[Finding] = Field(max_length=50)
    limitations: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------- response


class Usage(BaseModel):
    """Token usage summed over all attempts, when the provider reports it."""

    input_tokens: int | None = None
    output_tokens: int | None = None


FindingSource = Literal["llm", "static", "both"]


class ReviewedFinding(Finding):
    """A finding as returned to the client, after merging LLM and static analysis.

    Kept separate from Finding so the JSON schema sent to the LLM does not
    ask the model to invent `source` or `rule_id`.
    """

    # llm: model only; static: Ruff only; both: Ruff and the model agree.
    source: FindingSource = "llm"
    # Static analysis rule, e.g. "S307" (None for LLM-only findings).
    rule_id: str | None = Field(default=None, max_length=40)
    # None for static-only findings: a linter rule has no confidence score,
    # and inventing one would be a fake metric.
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)


class ReviewResponse(ReviewResult):
    # Up to 50 LLM findings plus up to 50 static findings.
    findings: list[ReviewedFinding] = Field(max_length=100)
    provider: str
    latency_ms: int = Field(ge=0)
    # Additive, optional metadata beyond the core contract.
    prompt_version: str
    attempts: int = Field(ge=1)
    usage: Usage


class HealthResponse(BaseModel):
    status: str
    provider: str
    # True if submitted code would be sent off this machine.
    external: bool
    prompt_version: str

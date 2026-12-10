// Mirrors backend/app/schemas.py. Keep both in sync when the contract changes.

export type Language = "python" | "javascript" | "typescript";
export type Focus = "security" | "bugs" | "performance" | "readability";
export type Severity = "info" | "low" | "medium" | "high" | "critical";
export type Category = "bug" | "security" | "performance" | "maintainability" | "style";

export interface ReviewRequest {
  language: Language;
  code: string;
  focus?: Focus;
}

/** llm: model only · static: Ruff only · both: Ruff and the model agree. */
export type FindingSource = "llm" | "static" | "both";

export interface Finding {
  id: string;
  category: Category;
  severity: Severity;
  start_line: number;
  end_line: number;
  title: string;
  explanation: string;
  suggestion: string;
  /** Model-reported; not a calibrated probability. Null for static-only findings. */
  confidence: number | null;
  source: FindingSource;
  /** Static-analysis rule id, e.g. "S307"; null for LLM-only findings. */
  rule_id: string | null;
}

export interface ReviewResponse {
  summary: string;
  findings: Finding[];
  limitations: string[];
  provider: string;
  latency_ms: number;
  prompt_version: string;
  attempts: number;
  usage: { input_tokens: number | null; output_tokens: number | null };
}

export interface HealthResponse {
  status: string;
  provider: string;
  external: boolean;
  prompt_version: string;
}

import type { Finding } from "@/lib/types";

// Where a finding came from. "both" means Ruff and the model independently
// flagged the same lines, which is a stronger signal than either alone.
const LABEL: Record<Finding["source"], string> = {
  llm: "LLM",
  static: "Ruff",
  both: "LLM + Ruff",
};

const STYLE: Record<Finding["source"], string> = {
  llm: "text-muted ring-line-strong",
  static: "text-ink ring-line-strong",
  both: "text-accent ring-accent/40",
};

export function SourceTag({ finding }: { finding: Finding }) {
  return (
    <span
      className={`inline-flex items-center gap-1 rounded px-1.5 py-px font-mono text-[10.5px] ring-1 ring-inset ${STYLE[finding.source]}`}
    >
      {LABEL[finding.source]}
      {finding.rule_id && <span className="text-muted">{finding.rule_id}</span>}
    </span>
  );
}

export function sourceDescription(finding: Finding): string {
  switch (finding.source) {
    case "static":
      return `Found by Ruff static analysis (rule ${finding.rule_id ?? "unknown"}); deterministic, no model involved.`;
    case "both":
      return `Flagged by both the model and Ruff (rule ${finding.rule_id ?? "unknown"}).`;
    default:
      return "Found by the model only.";
  }
}

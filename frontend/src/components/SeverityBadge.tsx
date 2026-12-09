import { SEVERITY_LABEL } from "@/lib/severity";
import type { Severity } from "@/lib/types";

const STYLES: Record<Severity, string> = {
  critical: "text-sev-critical bg-sev-critical/12 ring-sev-critical/30",
  high: "text-sev-high bg-sev-high/12 ring-sev-high/30",
  medium: "text-sev-medium bg-sev-medium/12 ring-sev-medium/30",
  low: "text-sev-low bg-sev-low/12 ring-sev-low/30",
  info: "text-sev-info bg-sev-info/12 ring-sev-info/30",
};

export function SeverityBadge({ severity }: { severity: Severity }) {
  return (
    <span
      className={`inline-flex shrink-0 items-center rounded px-1.5 py-0.5 text-[11px] font-semibold uppercase tracking-wide ring-1 ring-inset ${STYLES[severity]}`}
    >
      {SEVERITY_LABEL[severity]}
    </span>
  );
}

export function SeverityDot({ severity }: { severity: Severity }) {
  const color: Record<Severity, string> = {
    critical: "bg-sev-critical",
    high: "bg-sev-high",
    medium: "bg-sev-medium",
    low: "bg-sev-low",
    info: "bg-sev-info",
  };
  return <span aria-hidden className={`size-2 shrink-0 rounded-full ${color[severity]}`} />;
}

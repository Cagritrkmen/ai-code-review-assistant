import { formatLines } from "@/lib/severity";
import type { Finding } from "@/lib/types";

import { SeverityBadge } from "./SeverityBadge";
import { SourceTag, sourceDescription } from "./SourceTag";

interface FindingCardProps {
  finding: Finding;
  selected: boolean;
  onSelect(finding: Finding): void;
}

// All model text is rendered as plain React text nodes (auto-escaped).
// Never use dangerouslySetInnerHTML for model output.
export function FindingCard({ finding, selected, onSelect }: FindingCardProps) {
  const detailsId = `finding-${finding.id}-details`;
  return (
    <li
      className={`rounded-lg border transition-colors ${
        selected ? "border-line-strong bg-elevated" : "border-line bg-panel hover:border-line-strong"
      }`}
    >
      <button
        type="button"
        onClick={() => onSelect(finding)}
        aria-expanded={selected}
        aria-controls={detailsId}
        className="flex w-full items-start gap-3 rounded-lg px-3 py-2.5 text-left"
      >
        <SeverityBadge severity={finding.severity} />
        <span className="min-w-0 flex-1">
          <span className="block text-sm font-medium leading-snug text-ink">{finding.title}</span>
          <span className="mt-0.5 flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-muted">
            <span>{finding.category}</span>
            <SourceTag finding={finding} />
          </span>
        </span>
        <span className="shrink-0 font-mono text-xs text-muted">{formatLines(finding)}</span>
      </button>

      {selected && (
        <div id={detailsId} className="space-y-3 border-t border-line px-3 pb-3 pt-3 text-sm">
          <section>
            <h4 className="text-[11px] font-semibold uppercase tracking-wide text-muted">Why</h4>
            <p className="mt-1 whitespace-pre-wrap leading-relaxed text-ink">{finding.explanation}</p>
          </section>
          <section>
            <h4 className="text-[11px] font-semibold uppercase tracking-wide text-muted">
              Suggested fix
            </h4>
            <p className="mt-1 whitespace-pre-wrap rounded-md border border-line bg-canvas px-2.5 py-2 font-mono text-[12.5px] leading-relaxed text-ink">
              {finding.suggestion}
            </p>
          </section>
          <p className="text-xs text-muted">
            {sourceDescription(finding)}
            {finding.confidence !== null && (
              <>
                {" · "}Model-reported confidence{" "}
                <span className="font-mono text-ink">{finding.confidence.toFixed(2)}</span>
                <span> (not a calibrated probability)</span>
              </>
            )}
          </p>
        </div>
      )}
    </li>
  );
}

import { SEVERITIES, SEVERITY_LABEL, countBySeverity, sortFindings } from "@/lib/severity";
import type { Finding, ReviewResponse, Severity } from "@/lib/types";

import { FindingCard } from "./FindingCard";
import { SeverityDot } from "./SeverityBadge";

export type ReviewState =
  | { status: "idle" }
  | { status: "loading" }
  | { status: "error"; message: string }
  | { status: "success"; result: ReviewResponse };

interface FindingsPanelProps {
  state: ReviewState;
  /** True when the code was edited after the review finished. */
  stale: boolean;
  selectedId: string | null;
  onSelect(finding: Finding): void;
  /** Empty set = show all severities. */
  activeSeverities: ReadonlySet<Severity>;
  onToggleSeverity(severity: Severity): void;
  onClearFilters(): void;
  onRetry(): void;
}

export function FindingsPanel(props: FindingsPanelProps) {
  const { state } = props;
  return (
    <section
      aria-labelledby="findings-heading"
      className="flex min-h-0 flex-col rounded-xl border border-line bg-panel"
    >
      <header className="flex items-center justify-between border-b border-line px-4 py-3">
        <h2 id="findings-heading" className="text-sm font-semibold text-ink">
          Findings
        </h2>
        {state.status === "success" && <ResultMeta result={state.result} />}
      </header>
      <div className="min-h-0 flex-1 overflow-y-auto px-4 py-4">
        <PanelBody {...props} />
      </div>
      <p className="border-t border-line px-4 py-2.5 text-xs leading-relaxed text-muted">
        Findings are suggestions from an automated reviewer and can be wrong. Verify before changing
        code.
      </p>
    </section>
  );
}

function ResultMeta({ result }: { result: ReviewResponse }) {
  return (
    <p className="font-mono text-[11px] text-muted">
      {result.provider} · prompt {result.prompt_version} · {result.latency_ms} ms
      {result.attempts > 1 ? ` · ${result.attempts} attempts` : ""}
    </p>
  );
}

function PanelBody({
  state,
  stale,
  selectedId,
  onSelect,
  activeSeverities,
  onToggleSeverity,
  onClearFilters,
  onRetry,
}: FindingsPanelProps) {
  if (state.status === "idle") {
    return (
      <EmptyState title="No review yet">
        Paste code or load a sample, then press <Kbd>Review</Kbd> or <Kbd>Ctrl</Kbd>+<Kbd>Enter</Kbd>{" "}
        in the editor.
      </EmptyState>
    );
  }

  if (state.status === "loading") {
    return (
      <div aria-busy="true">
        <p className="sr-only">Reviewing code…</p>
        <ul className="space-y-2" aria-hidden>
          {[0, 1, 2].map((i) => (
            <li key={i} className="h-14 animate-pulse rounded-lg border border-line bg-elevated" />
          ))}
        </ul>
      </div>
    );
  }

  if (state.status === "error") {
    return (
      <div role="alert" className="rounded-lg border border-sev-critical/40 bg-sev-critical/8 p-4">
        <p className="text-sm font-medium text-ink">Review failed</p>
        <p className="mt-1 text-sm text-muted">{state.message}</p>
        <button
          type="button"
          onClick={onRetry}
          className="mt-3 rounded-md border border-line-strong px-3 py-1.5 text-sm text-ink hover:bg-elevated"
        >
          Try again
        </button>
      </div>
    );
  }

  const { result } = state;
  const counts = countBySeverity(result.findings);
  const visible = sortFindings(result.findings).filter(
    (f) => activeSeverities.size === 0 || activeSeverities.has(f.severity),
  );

  return (
    <div className="space-y-4">
      {stale && (
        <p
          role="status"
          className="rounded-lg border border-sev-medium/40 bg-sev-medium/8 px-3 py-2 text-xs text-ink"
        >
          The code changed after this review. Line references may be out of date. Run the review
          again.
        </p>
      )}

      <p className="text-sm leading-relaxed text-ink">{result.summary}</p>

      {result.findings.length > 0 && (
        <div role="group" aria-label="Filter by severity" className="flex flex-wrap gap-1.5">
          {SEVERITIES.filter((s) => counts[s] > 0).map((severity) => {
            const active = activeSeverities.has(severity);
            return (
              <button
                key={severity}
                type="button"
                aria-pressed={active}
                onClick={() => onToggleSeverity(severity)}
                className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs transition-colors ${
                  active
                    ? "border-line-strong bg-elevated text-ink"
                    : "border-line text-muted hover:text-ink"
                }`}
              >
                <SeverityDot severity={severity} />
                {SEVERITY_LABEL[severity]}
                <span className="font-mono">{counts[severity]}</span>
              </button>
            );
          })}
          {activeSeverities.size > 0 && (
            <button
              type="button"
              onClick={onClearFilters}
              className="px-2 py-1 text-xs text-muted underline-offset-2 hover:text-ink hover:underline"
            >
              Clear
            </button>
          )}
        </div>
      )}

      {result.findings.length === 0 ? (
        <EmptyState title="No findings">
          The reviewer did not report issues. This does not prove the code is correct or secure.
        </EmptyState>
      ) : visible.length === 0 ? (
        <EmptyState title="No findings match the selected severities" />
      ) : (
        <ul className="space-y-2" aria-label={`${visible.length} findings`}>
          {visible.map((finding) => (
            <FindingCard
              key={finding.id}
              finding={finding}
              selected={finding.id === selectedId}
              onSelect={onSelect}
            />
          ))}
        </ul>
      )}

      {result.limitations.length > 0 && (
        <details className="rounded-lg border border-line px-3 py-2 text-xs text-muted">
          <summary className="cursor-pointer select-none text-ink">
            Limitations ({result.limitations.length})
          </summary>
          <ul className="mt-2 list-disc space-y-1 pl-4">
            {result.limitations.map((note, i) => (
              <li key={i}>{note}</li>
            ))}
          </ul>
        </details>
      )}
    </div>
  );
}

function EmptyState({ title, children }: { title: string; children?: React.ReactNode }) {
  return (
    <div className="rounded-lg border border-dashed border-line px-4 py-8 text-center">
      <p className="text-sm font-medium text-ink">{title}</p>
      {children && <p className="mx-auto mt-1.5 max-w-xs text-sm text-muted">{children}</p>}
    </div>
  );
}

function Kbd({ children }: { children: React.ReactNode }) {
  return (
    <kbd className="rounded border border-line-strong bg-elevated px-1 py-px font-mono text-[11px] text-ink">
      {children}
    </kbd>
  );
}

"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { ApiError, fetchHealth, requestReview } from "@/lib/api";
import { MAX_CODE_CHARS, MAX_CODE_LINES, countLines } from "@/lib/limits";
import { SAMPLES } from "@/lib/samples";
import type { Finding, Focus, HealthResponse, Language, Severity } from "@/lib/types";

import { CodeEditor, type CodeEditorHandle, type EditorHighlight } from "./CodeEditor";
import { FindingsPanel, type ReviewState } from "./FindingsPanel";

const LANGUAGES: { value: Language; label: string }[] = [
  { value: "python", label: "Python" },
  { value: "javascript", label: "JavaScript" },
  { value: "typescript", label: "TypeScript" },
];

const FOCUSES: { value: Focus | ""; label: string }[] = [
  { value: "", label: "General" },
  { value: "security", label: "Security" },
  { value: "bugs", label: "Bugs" },
  { value: "performance", label: "Performance" },
  { value: "readability", label: "Readability" },
];

/**
 * State container: owns all review state and passes data + callbacks down
 * to presentational components (CodeEditor, FindingsPanel).
 */
export function ReviewWorkbench() {
  const [code, setCode] = useState(SAMPLES[0].code);
  const [language, setLanguage] = useState<Language>(SAMPLES[0].language);
  const [focus, setFocus] = useState<Focus | "">("");
  const [review, setReview] = useState<ReviewState>({ status: "idle" });
  const [reviewedCode, setReviewedCode] = useState<string | null>(null);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [severities, setSeverities] = useState<ReadonlySet<Severity>>(new Set());
  const [health, setHealth] = useState<HealthResponse | null | undefined>(undefined);
  const [externalConsent, setExternalConsent] = useState(false);
  const [announcement, setAnnouncement] = useState("");

  const editorRef = useRef<CodeEditorHandle>(null);
  const abortRef = useRef<AbortController | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    fetchHealth(controller.signal).then((h) => {
      if (!controller.signal.aborted) setHealth(h);
    });
    return () => controller.abort();
  }, []);

  const lineCount = countLines(code);
  const tooLarge = code.length > MAX_CODE_CHARS || lineCount > MAX_CODE_LINES;
  const isEmpty = code.trim().length === 0;
  const needsConsent = health?.external === true && !externalConsent;
  const loading = review.status === "loading";
  const canReview = !loading && !isEmpty && !tooLarge && !needsConsent;

  const runReview = useCallback(async () => {
    if (!canReview) return;
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    const submitted = code;
    setReview({ status: "loading" });
    setSelectedId(null);
    setSeverities(new Set());
    setAnnouncement("Reviewing code…");
    try {
      const result = await requestReview(
        { language, code: submitted, ...(focus ? { focus } : {}) },
        controller.signal,
      );
      setReview({ status: "success", result });
      setReviewedCode(submitted);
      setAnnouncement(`Review complete: ${result.findings.length} findings.`);
    } catch (error) {
      if (error instanceof DOMException && error.name === "AbortError") return;
      const message = error instanceof ApiError ? error.message : "Unexpected error.";
      setReview({ status: "error", message });
      setAnnouncement(`Review failed. ${message}`);
    }
  }, [canReview, code, language, focus]);

  const cancelReview = () => {
    abortRef.current?.abort();
    setReview({ status: "idle" });
    setAnnouncement("Review cancelled.");
  };

  const selectFinding = (finding: Finding) => {
    const deselect = finding.id === selectedId;
    setSelectedId(deselect ? null : finding.id);
    if (!deselect) editorRef.current?.revealLine(finding.start_line);
  };

  const toggleSeverity = (severity: Severity) =>
    setSeverities((current) => {
      const next = new Set(current);
      if (next.has(severity)) next.delete(severity);
      else next.add(severity);
      return next;
    });

  const loadSample = (id: string) => {
    const sample = SAMPLES.find((s) => s.id === id);
    if (!sample) return;
    setCode(sample.code);
    setLanguage(sample.language);
  };

  const highlights = useMemo<EditorHighlight[]>(() => {
    if (review.status !== "success") return [];
    return review.result.findings
      .filter((f) => severities.size === 0 || severities.has(f.severity))
      .map((f) => ({
        startLine: f.start_line,
        endLine: f.end_line,
        severity: f.severity,
        selected: f.id === selectedId,
      }));
  }, [review, severities, selectedId]);

  const stale = review.status === "success" && reviewedCode !== code;

  return (
    <div className="flex min-h-dvh flex-col">
      <header className="flex h-12 shrink-0 items-center justify-between border-b border-line px-4">
        <div className="flex items-center gap-2.5">
          <span aria-hidden className="grid size-6 place-items-center rounded-md bg-accent">
            <span className="font-mono text-[11px] font-bold text-accent-ink">{"</>"}</span>
          </span>
          <h1 className="text-sm font-semibold tracking-tight text-ink">Code Review Assistant</h1>
        </div>
        <ProviderStatus health={health} />
      </header>

      <main className="grid flex-1 gap-3 p-3 lg:h-[calc(100dvh-3rem)] lg:grid-cols-[minmax(0,1.5fr)_minmax(340px,1fr)]">
        <section
          aria-label="Code input"
          className="flex min-h-[460px] flex-col overflow-hidden rounded-xl border border-line bg-panel lg:min-h-0"
        >
          <div className="flex flex-wrap items-end gap-2 border-b border-line px-3 py-2.5">
            <Select
              label="Language"
              value={language}
              onChange={(v) => setLanguage(v as Language)}
              options={LANGUAGES}
            />
            <Select
              label="Focus"
              value={focus}
              onChange={(v) => setFocus(v as Focus | "")}
              options={FOCUSES}
            />
            <Select
              label="Sample"
              value=""
              onChange={loadSample}
              options={[
                { value: "", label: "Load sample…" },
                ...SAMPLES.map((s) => ({ value: s.id, label: s.label })),
              ]}
            />
            <div className="ml-auto flex items-center gap-2">
              {loading && (
                <button
                  type="button"
                  onClick={cancelReview}
                  className="h-8 rounded-md border border-line-strong px-3 text-sm text-ink hover:bg-elevated"
                >
                  Cancel
                </button>
              )}
              <button
                type="button"
                onClick={runReview}
                disabled={!canReview}
                className="inline-flex h-8 items-center gap-2 rounded-md bg-accent px-3.5 text-sm font-semibold text-accent-ink transition-opacity hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-40"
              >
                {loading ? "Reviewing…" : "Review"}
                {!loading && (
                  <span className="hidden font-mono text-[11px] font-normal opacity-70 sm:inline">
                    Ctrl+↵
                  </span>
                )}
              </button>
            </div>
          </div>

          {health?.external && (
            <label className="flex items-start gap-2 border-b border-line bg-sev-medium/8 px-3 py-2 text-xs text-ink">
              <input
                type="checkbox"
                checked={externalConsent}
                onChange={(e) => setExternalConsent(e.target.checked)}
                className="mt-0.5 accent-[var(--color-accent)]"
              />
              <span>
                Reviews use an external provider ({health.provider}). Your code will leave this
                machine. Do not submit secrets or confidential code. I understand.
              </span>
            </label>
          )}

          <div className="min-h-0 flex-1">
            <CodeEditor
              ref={editorRef}
              value={code}
              language={language}
              highlights={highlights}
              onChange={setCode}
              onSubmit={runReview}
            />
          </div>

          <footer className="flex items-center justify-between gap-3 border-t border-line px-3 py-1.5 font-mono text-[11px] text-muted">
            <span>
              {lineCount.toLocaleString("en-US")} / {MAX_CODE_LINES.toLocaleString("en-US")} lines ·{" "}
              {code.length.toLocaleString("en-US")} / {MAX_CODE_CHARS.toLocaleString("en-US")} chars
            </span>
            {tooLarge && <span className="text-sev-high">Too large to review</span>}
            {!tooLarge && (
              <span className="hidden sm:inline">Code is reviewed as text, never executed</span>
            )}
          </footer>
        </section>

        <FindingsPanel
          state={review}
          stale={stale}
          selectedId={selectedId}
          onSelect={selectFinding}
          activeSeverities={severities}
          onToggleSeverity={toggleSeverity}
          onClearFilters={() => setSeverities(new Set())}
          onRetry={runReview}
        />
      </main>

      <p aria-live="polite" className="sr-only">
        {announcement}
      </p>
    </div>
  );
}

function ProviderStatus({ health }: { health: HealthResponse | null | undefined }) {
  if (health === undefined) {
    return <span className="text-xs text-muted">Connecting…</span>;
  }
  if (health === null) {
    return (
      <span className="inline-flex items-center gap-1.5 text-xs text-sev-high">
        <span aria-hidden className="size-1.5 rounded-full bg-sev-high" />
        Backend unreachable
      </span>
    );
  }
  return (
    <span className="inline-flex items-center gap-1.5 text-xs text-muted">
      <span
        aria-hidden
        className={`size-1.5 rounded-full ${health.external ? "bg-sev-medium" : "bg-accent"}`}
      />
      <span>
        Provider: <span className="font-mono text-ink">{health.provider}</span>
        {health.external ? " · external" : " · local"}
      </span>
    </span>
  );
}

interface SelectProps {
  label: string;
  value: string;
  options: { value: string; label: string }[];
  onChange(value: string): void;
}

function Select({ label, value, options, onChange }: SelectProps) {
  return (
    <label className="flex flex-col gap-1">
      <span className="text-[11px] font-medium uppercase tracking-wide text-muted">{label}</span>
      <select
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="h-8 rounded-md border border-line bg-elevated px-2 text-sm text-ink hover:border-line-strong"
      >
        {options.map((o) => (
          <option key={o.value} value={o.value}>
            {o.label}
          </option>
        ))}
      </select>
    </label>
  );
}

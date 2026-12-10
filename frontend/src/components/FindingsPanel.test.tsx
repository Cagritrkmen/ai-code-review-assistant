import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import type { Finding, ReviewResponse, Severity } from "@/lib/types";

import { FindingsPanel, type ReviewState } from "./FindingsPanel";

const finding = (overrides: Partial<Finding>): Finding => ({
  id: "F1",
  category: "bug",
  severity: "low",
  start_line: 1,
  end_line: 1,
  title: "Title",
  explanation: "Explanation",
  suggestion: "Suggestion",
  confidence: 0.5,
  source: "llm",
  rule_id: null,
  ...overrides,
});

const result = (findings: Finding[], limitations: string[] = []): ReviewResponse => ({
  summary: "Summary text",
  findings,
  limitations,
  provider: "mock",
  latency_ms: 3,
  prompt_version: "v2",
  attempts: 1,
  usage: { input_tokens: null, output_tokens: null },
});

function renderPanel(state: ReviewState, overrides: Partial<Parameters<typeof FindingsPanel>[0]> = {}) {
  const props = {
    state,
    stale: false,
    selectedId: null,
    onSelect: vi.fn(),
    activeSeverities: new Set<Severity>(),
    onToggleSeverity: vi.fn(),
    onClearFilters: vi.fn(),
    onRetry: vi.fn(),
    ...overrides,
  };
  render(<FindingsPanel {...props} />);
  return props;
}

describe("FindingsPanel", () => {
  it("shows an idle empty state", () => {
    renderPanel({ status: "idle" });
    expect(screen.getByText("No review yet")).toBeInTheDocument();
  });

  it("shows a busy loading state", () => {
    renderPanel({ status: "loading" });
    expect(screen.getByText("Reviewing code…")).toBeInTheDocument();
  });

  it("shows errors as an alert with a retry action", async () => {
    const props = renderPanel({ status: "error", message: "The review timed out." });
    expect(screen.getByRole("alert")).toHaveTextContent("The review timed out.");
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(props.onRetry).toHaveBeenCalledOnce();
  });

  it("lists findings sorted by severity", () => {
    renderPanel({
      status: "success",
      result: result([
        finding({ id: "F1", severity: "low", title: "Minor thing" }),
        finding({ id: "F2", severity: "critical", title: "Big problem", start_line: 4 }),
      ]),
    });
    const items = within(screen.getByRole("list", { name: "2 findings" })).getAllByRole("button");
    expect(items[0]).toHaveTextContent("Big problem");
    expect(items[0]).toHaveTextContent("L4");
    expect(items[1]).toHaveTextContent("Minor thing");
  });

  it("selects a finding and shows details only for the selected one", async () => {
    const f = finding({ id: "F1", title: "Use of eval()", explanation: "Dangerous" });
    const props = renderPanel({ status: "success", result: result([f]) }, { selectedId: "F1" });
    const button = screen.getByRole("button", { name: /Use of eval/ });
    expect(button).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByText("Dangerous")).toBeInTheDocument();
    await userEvent.click(button);
    expect(props.onSelect).toHaveBeenCalledWith(f);
  });

  it("filters by severity using toggle buttons", async () => {
    const props = renderPanel(
      {
        status: "success",
        result: result([
          finding({ id: "F1", severity: "high", title: "High one" }),
          finding({ id: "F2", severity: "low", title: "Low one" }),
        ]),
      },
      { activeSeverities: new Set<Severity>(["high"]) },
    );
    expect(screen.getByText("High one")).toBeInTheDocument();
    expect(screen.queryByText("Low one")).not.toBeInTheDocument();
    const highChip = screen.getByRole("button", { name: /High\s*1/ });
    expect(highChip).toHaveAttribute("aria-pressed", "true");
    await userEvent.click(screen.getByRole("button", { name: /Low\s*1/ }));
    expect(props.onToggleSeverity).toHaveBeenCalledWith("low");
  });

  it("explains that no findings is not proof of correctness", () => {
    renderPanel({ status: "success", result: result([]) });
    expect(screen.getByText(/does not prove the code is correct/)).toBeInTheDocument();
  });

  it("renders model text as plain text, never as HTML", () => {
    renderPanel(
      {
        status: "success",
        result: result([finding({ title: '<img src=x onerror="alert(1)">' })]),
      },
      { selectedId: "F1" },
    );
    expect(screen.getByText('<img src=x onerror="alert(1)">')).toBeInTheDocument();
    expect(document.querySelector("img")).toBeNull();
  });

  it("warns when the code changed after the review", () => {
    renderPanel({ status: "success", result: result([]) }, { stale: true });
    expect(screen.getByRole("status")).toHaveTextContent(/Line references may be out of date/);
  });

  it("shows limitations", () => {
    renderPanel({ status: "success", result: result([], ["1 finding(s) referenced lines outside"]) });
    expect(screen.getByText("Limitations (1)")).toBeInTheDocument();
  });
});

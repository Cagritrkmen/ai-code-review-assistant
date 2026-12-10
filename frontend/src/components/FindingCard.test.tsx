import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import type { Finding } from "@/lib/types";

import { FindingCard } from "./FindingCard";

const base: Finding = {
  id: "F1",
  category: "security",
  severity: "high",
  start_line: 3,
  end_line: 3,
  title: "Use of eval()",
  explanation: "Explanation",
  suggestion: "Suggestion",
  confidence: 0.8,
  source: "llm",
  rule_id: null,
};

function renderCard(overrides: Partial<Finding>, selected = true) {
  render(
    <ul>
      <FindingCard finding={{ ...base, ...overrides }} selected={selected} onSelect={vi.fn()} />
    </ul>,
  );
}

describe("FindingCard source", () => {
  it("labels LLM-only findings and shows model confidence", () => {
    renderCard({});
    expect(screen.getByText("LLM")).toBeInTheDocument();
    expect(screen.getByText(/found by the model only/i)).toBeInTheDocument();
    expect(screen.getByText("0.80")).toBeInTheDocument();
  });

  it("labels static findings with the Ruff rule and hides the missing confidence", () => {
    renderCard({ source: "static", rule_id: "S307", confidence: null });
    expect(screen.getByText("Ruff")).toBeInTheDocument();
    expect(screen.getByText("S307")).toBeInTheDocument();
    expect(screen.getByText(/deterministic, no model involved/i)).toBeInTheDocument();
    expect(screen.queryByText(/confidence/i)).not.toBeInTheDocument();
  });

  it("marks agreement between the model and Ruff", () => {
    renderCard({ source: "both", rule_id: "S608" }, false);
    expect(screen.getByText("LLM + Ruff")).toBeInTheDocument();
    expect(screen.getByText("S608")).toBeInTheDocument();
  });
});

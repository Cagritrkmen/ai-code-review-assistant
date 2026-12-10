import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { ReviewResponse } from "@/lib/types";

import { ReviewWorkbench } from "./ReviewWorkbench";

// CodeMirror needs real layout APIs that jsdom lacks; replace the editor
// with a textarea that honours the same props. The editor itself is
// covered by the end-to-end manual check and CodeEditor.test.tsx.
const revealLine = vi.fn();
vi.mock("./CodeEditor", () => ({
  CodeEditor: ({
    value,
    onChange,
    ref,
  }: {
    value: string;
    onChange(v: string): void;
    ref?: { current: unknown };
  }) => {
    if (ref && typeof ref === "object") ref.current = { revealLine };
    return <textarea aria-label="code" value={value} onChange={(e) => onChange(e.target.value)} />;
  },
}));

const REVIEW: ReviewResponse = {
  summary: "Mock review found 1 potential issue(s).",
  findings: [
    {
      id: "F1",
      category: "security",
      severity: "high",
      start_line: 7,
      end_line: 7,
      title: "Use of eval()",
      explanation: "eval() executes arbitrary code.",
      suggestion: "Use json.loads.",
      confidence: 0.9,
      source: "llm",
      rule_id: null,
    },
  ],
  limitations: [],
  provider: "mock",
  latency_ms: 2,
  prompt_version: "v2",
  attempts: 1,
  usage: { input_tokens: null, output_tokens: null },
};

const HEALTH = { status: "ok", provider: "mock", external: false, prompt_version: "v2" };

function mockFetch(reviewResponse: () => Promise<Response>) {
  const fetchMock = vi.fn<(url: string, init?: RequestInit) => Promise<Response>>((url) =>
    url === "/api/health"
      ? Promise.resolve(new Response(JSON.stringify(HEALTH)))
      : reviewResponse(),
  );
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

beforeEach(() => revealLine.mockReset());
afterEach(() => vi.unstubAllGlobals());

describe("ReviewWorkbench", () => {
  it("reviews code and links a finding to its line", async () => {
    const fetchMock = mockFetch(() => Promise.resolve(new Response(JSON.stringify(REVIEW))));
    render(<ReviewWorkbench />);

    expect(await screen.findByText("mock")).toBeInTheDocument(); // provider badge
    await userEvent.click(screen.getByRole("button", { name: /^Review/ }));

    const card = await screen.findByRole("button", { name: /Use of eval/ });
    const reviewCall = fetchMock.mock.calls.find(([url]) => url === "/api/reviews")!;
    expect(JSON.parse(reviewCall[1]!.body as string)).toMatchObject({
      language: "python",
    });

    await userEvent.click(card);
    expect(revealLine).toHaveBeenCalledWith(7);
    expect(screen.getByText("Use json.loads.")).toBeInTheDocument();
  });

  it("shows a loading state, then a friendly error message", async () => {
    let respond!: (r: Response) => void;
    mockFetch(() => new Promise<Response>((resolve) => (respond = resolve)));
    render(<ReviewWorkbench />);

    await userEvent.click(screen.getByRole("button", { name: /^Review/ }));
    expect(screen.getByRole("button", { name: "Reviewing…" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Cancel" })).toBeInTheDocument();

    respond(new Response("{}", { status: 504 }));
    expect(await screen.findByRole("alert")).toHaveTextContent("The review timed out.");
  });

  it("disables review for empty code", async () => {
    mockFetch(() => Promise.resolve(new Response(JSON.stringify(REVIEW))));
    render(<ReviewWorkbench />);
    await userEvent.clear(screen.getByLabelText("code"));
    expect(screen.getByRole("button", { name: /^Review/ })).toBeDisabled();
  });

  it("marks results as stale after the code is edited", async () => {
    mockFetch(() => Promise.resolve(new Response(JSON.stringify(REVIEW))));
    render(<ReviewWorkbench />);
    await userEvent.click(screen.getByRole("button", { name: /^Review/ }));
    await screen.findByRole("button", { name: /Use of eval/ });

    await userEvent.type(screen.getByLabelText("code"), "\nx = 1");
    await waitFor(() =>
      expect(screen.getByText(/Line references may be out of date/)).toBeInTheDocument(),
    );
  });

  it("requires consent before sending code to an external provider", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(() =>
        Promise.resolve(new Response(JSON.stringify({ ...HEALTH, provider: "hosted", external: true }))),
      ),
    );
    render(<ReviewWorkbench />);
    const consent = await screen.findByRole("checkbox", { name: /Your code will leave this machine/ });
    const reviewButton = screen.getByRole("button", { name: /^Review/ });
    expect(reviewButton).toBeDisabled();
    await userEvent.click(consent);
    expect(reviewButton).toBeEnabled();
  });
});

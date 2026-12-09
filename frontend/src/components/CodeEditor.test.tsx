import { render, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { CodeEditor } from "./CodeEditor";

// Smoke test of the real CodeMirror integration in jsdom: the document
// renders, and line highlights become decorated line elements.
describe("CodeEditor", () => {
  it("renders code and applies severity highlights to the right lines", async () => {
    const { container } = render(
      <CodeEditor
        value={"a = 1\nb = eval(x)\nc = 3"}
        language="python"
        highlights={[{ startLine: 2, endLine: 2, severity: "high", selected: true }]}
        onChange={vi.fn()}
        onSubmit={vi.fn()}
      />,
    );

    await waitFor(() => {
      const lines = container.querySelectorAll(".cm-line");
      expect(lines).toHaveLength(3);
      expect(lines[1]).toHaveClass("cm-finding", "cm-finding-high", "cm-finding-selected");
      expect(lines[0]).not.toHaveClass("cm-finding");
    });
    expect(container.querySelector("[aria-label^='Source code editor']")).not.toBeNull();
  });
});

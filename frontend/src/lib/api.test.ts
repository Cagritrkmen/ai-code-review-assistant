import { afterEach, describe, expect, it, vi } from "vitest";

import { ApiError, messageForStatus, requestReview } from "./api";
import { countLines } from "./limits";
import { formatLines, sortFindings } from "./severity";
import type { Finding } from "./types";

afterEach(() => vi.unstubAllGlobals());

const finding = (overrides: Partial<Finding>): Finding => ({
  id: "F1",
  category: "bug",
  severity: "low",
  start_line: 1,
  end_line: 1,
  title: "t",
  explanation: "e",
  suggestion: "s",
  confidence: 0.5,
  source: "llm",
  rule_id: null,
  ...overrides,
});

describe("requestReview", () => {
  it("posts JSON to the same-origin proxy and returns the body", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ summary: "ok", findings: [] }), { status: 200 }),
    );
    vi.stubGlobal("fetch", fetchMock);

    const result = await requestReview({ language: "python", code: "x = 1" });

    expect(result.summary).toBe("ok");
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe("/api/reviews");
    expect(init.method).toBe("POST");
    expect(JSON.parse(init.body)).toEqual({ language: "python", code: "x = 1" });
  });

  it.each([413, 422, 502, 503, 504])("maps HTTP %i to a user-facing ApiError", async (status) => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response("{}", { status })));
    const promise = requestReview({ language: "python", code: "x" });
    await expect(promise).rejects.toBeInstanceOf(ApiError);
    await expect(promise).rejects.toMatchObject({ status, message: messageForStatus(status) });
  });

  it("reports network failures without a status", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("Failed to fetch")));
    await expect(requestReview({ language: "python", code: "x" })).rejects.toMatchObject({
      status: null,
    });
  });
});

describe("helpers", () => {
  it("sorts by severity then line", () => {
    const sorted = sortFindings([
      finding({ id: "a", severity: "low", start_line: 1 }),
      finding({ id: "b", severity: "critical", start_line: 9 }),
      finding({ id: "c", severity: "critical", start_line: 2 }),
    ]);
    expect(sorted.map((f) => f.id)).toEqual(["c", "b", "a"]);
  });

  it("formats line ranges", () => {
    expect(formatLines({ start_line: 3, end_line: 3 })).toBe("L3");
    expect(formatLines({ start_line: 3, end_line: 5 })).toBe("L3–5");
  });

  it("counts lines like the backend", () => {
    expect(countLines("a\r\nb\rc\nd")).toBe(4);
  });
});

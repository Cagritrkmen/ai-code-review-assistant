import type { HealthResponse, ReviewRequest, ReviewResponse } from "./types";

/** An error with a message that is safe and useful to show to the user. */
export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number | null,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

const STATUS_MESSAGES: Record<number, string> = {
  413: "The code is too large to review. Try a smaller file or a single function.",
  422: "The request was rejected. Check that code is not empty and the language is supported.",
  502: "The review provider failed or returned an invalid response. Please try again.",
  503: "The reviewer is busy or unavailable. Please try again in a moment.",
  504: "The review timed out. Try a smaller piece of code.",
};

export function messageForStatus(status: number): string {
  return STATUS_MESSAGES[status] ?? `Unexpected server error (HTTP ${status}).`;
}

/**
 * POST /api/reviews. Same-origin: Next.js proxies it to FastAPI, so no
 * backend URL or secret is ever present in browser code.
 */
export async function requestReview(
  body: ReviewRequest,
  signal?: AbortSignal,
): Promise<ReviewResponse> {
  let response: Response;
  try {
    response = await fetch("/api/reviews", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
      signal,
    });
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") throw error;
    throw new ApiError("Could not reach the server. Is the backend running?", null);
  }

  if (!response.ok) {
    throw new ApiError(messageForStatus(response.status), response.status);
  }
  return (await response.json()) as ReviewResponse;
}

export async function fetchHealth(signal?: AbortSignal): Promise<HealthResponse | null> {
  try {
    const response = await fetch("/api/health", { signal });
    return response.ok ? ((await response.json()) as HealthResponse) : null;
  } catch {
    return null;
  }
}

# CV bullets (truthful as of 2026-12-09)

Every claim below is backed by code and tests in this repository. Update the numbers only after
a real run; do not add LLM accuracy claims until an LLM evaluation has actually been run.

- Built a full-stack AI code review assistant: Next.js/TypeScript frontend and a FastAPI/Pydantic
  backend that return line-grounded, schema-validated review findings for Python and JS/TS.
- Designed a provider-agnostic LLM pipeline (mock and local Ollama adapters) with structured
  output, JSON-schema validation, one bounded retry with error feedback, per-attempt timeouts and
  fail-fast concurrency limits, each mapped to explicit HTTP errors (413/502/503/504).
- Reduced hallucinated references by checking every reported line range against the submitted
  code, dropping invalid findings and disclosing the count to the user.
- Hardened the pipeline against prompt injection in reviewed code: line-numbered delimiters, an
  untrusted-data system prompt, enum-only user options, no model tools. Tests cover delimiter
  escape attempts and HTML in model output.
- Built an evaluation harness (14 labelled cases incl. clean negatives and injection comments)
  that measures precision, recall, F1, latency and token usage, with a matching rule defined
  before scoring.
- Wrote 79 automated tests (53 pytest, 26 Vitest/Testing Library). Containerised the app with
  multi-stage Docker builds, non-root users, a health check and Docker Compose.
- Diagnosed a CodeMirror gutter misalignment on cold page loads by tracing layout metrics
  through the Chrome DevTools Protocol, and fixed it with a ResizeObserver-triggered re-measure.

## Do NOT claim (not done or not measured)

- Any LLM accuracy / precision / recall figure (only the regex mock has been evaluated).
- Production deployment, authentication, user traffic, or hosted-LLM integration.
- That Docker images were built and run (the Docker daemon was not running when this was
  written; see PROGRESS.md for verification status).

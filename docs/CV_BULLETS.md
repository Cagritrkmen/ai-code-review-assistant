# CV bullets (truthful as of 2026-12-10)

Every claim below is backed by code, tests or saved eval reports in this repository. Update the
numbers only after a real run.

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
- Benchmarked local models on that harness: qwen2.5-coder:7b reached precision 0.64 / recall
  0.75 (F1 0.69) against 0.36 / 0.42 for gemma3:4b and 0.33 recall for a regex baseline. A
  stricter prompt (v2) cut false positives on clean code with no loss of recall, and neither
  model obeyed embedded prompt-injection comments.
- Added a hybrid review path that runs Ruff static analysis in parallel with the LLM and merges
  agreeing findings. The Ruff subprocess is locked down: stdin input, config files and `# noqa`
  ignored, timeout, and a test that proves code is parsed, not executed. Measured the trade-off:
  recall went from 0.75 to 0.83, precision from 0.64 to 0.59, and F1 was unchanged at 0.69.
- Wrote 102 automated tests (73 pytest, 29 Vitest/Testing Library). Containerised the app with
  multi-stage Docker builds, non-root users, a health check and Docker Compose, and verified the
  full stack end to end, including the containerised backend calling a local Ollama model.
- Diagnosed a CodeMirror gutter misalignment on cold page loads by tracing layout metrics
  through the Chrome DevTools Protocol, and fixed it with a ResizeObserver-triggered re-measure.

## Do NOT claim (not done or not measured)

- That the accuracy figures generalise: the benchmark has 14 small, hand-labelled cases and
  one run per configuration. Present them as a small benchmark, not a production metric.
- Production deployment, authentication, user traffic, or hosted-LLM integration.
- GPU/latency claims beyond the measured local median latencies (5-13 s per review).

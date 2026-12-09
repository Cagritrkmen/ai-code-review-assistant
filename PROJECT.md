# AI Code Review Assistant
## Goal
Review pasted or uploaded source code and return structured, evidence-based findings with line ranges, severity, explanation and suggested fixes. It is an advisory tool, not a guarantee of correctness or security.
## MVP
Next.js + TypeScript + Tailwind frontend; Monaco editor if useful; Python FastAPI + Pydantic backend; provider adapter for local Ollama or approved hosted LLM; pytest; Docker Compose. Start with a mock provider so no API costs are required. Choose exact versions after checking compatibility. Support Python and JavaScript/TypeScript initially. No database required for first milestone; SQLite history optional later. No RAG or vector database unless justified by a later feature.
## Architecture
Browser -> POST /api/reviews -> validation -> line-numbered source -> prompt builder -> LLM adapter -> schema validation -> line range verification -> response. Never execute submitted code. Limit input size, timeouts and concurrency. Keep provider secrets server-side. Treat source comments as untrusted; no model tools or shell access. Avoid logging raw source and secrets. Clearly warn before external transmission. Findings are suggestions; verify manually.
## API contract
POST /api/reviews: {language, code, focus?}. Response: {summary, findings:[{id, category, severity, start_line, end_line, title, explanation, suggestion, confidence}], limitations, provider, latency_ms}. Severity enum info/low/medium/high/critical. Confidence is model-reported, not calibrated. Reject invalid ranges and malformed output; bounded retry or explicit error. No invented quality score; optional transparent rubric later.
## Milestones
1. Architecture, repository scaffold, mock API, health endpoint and tests.
2. Prompt design, provider adapter, structured outputs, validation, timeout/error handling.
3. Professional editor and findings UI, line highlighting, loading/error/empty states, accessibility.
4. Evaluation: curated labeled examples, clean code negatives, prompt injection comments, malformed output, invalid line references. Compare prompt versions on same fixtures; measure precision, recall, false positives, latency and token usage when available. Record real results only.
5. Docker Compose, README, screenshots, demo, security limitations and truthful CV bullets.
6. Optional: static analysis (Ruff/ESLint) in controlled environment, diff review, GitHub integration with least privilege and explicit approval. Never execute untrusted code; do not auto-apply or post changes.
## Acceptance
Mock mode works without credentials; API validates inputs/outputs; UI links findings to valid lines; tests cover errors and injection cases; README explains setup and limitations. Real provider integration is separately verified if enabled.

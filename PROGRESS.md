# Progress
- [x] Architecture approved (2026-12-09: venv + pip, git initialised, mock provider first)
- [x] Mock API (Milestone 1)
- [x] LLM integration (Milestone 2) — verified against real local models (2026-12-10)
- [x] Frontend (Milestone 3)
- [x] Evaluation (Milestone 4) — mock, gemma3:4b and qwen2.5-coder:7b measured
- [x] Docker and documentation (Milestone 5) — images built and run end to end (2026-12-10)
- [ ] Learner answers interview questions (deferred to the end at learner's request)
- [x] Milestone 6: Ruff static analysis merged with LLM findings (2026-12-10). Diff review and
      GitHub integration are deliberately out of scope.

## Open verification items
- None. Both earlier items (Docker build, real LLM run) were closed on 2026-12-10; see
  "Verification pass" at the end.

## Milestone 1: Scaffold, mock API, health endpoint, tests (2026-12-09)

### Completed
- `backend/` FastAPI app: `GET /health`, `POST /api/reviews`.
- Pydantic contract (`app/schemas.py`): strict request (`extra="forbid"`, language/focus enums,
  blank code rejected); `Finding` validation (severity/category enums, 1-based lines,
  `start_line <= end_line`, confidence in [0, 1]).
- Provider adapter interface (`app/providers/base.py`) + deterministic `MockProvider`
  that returns a raw JSON string (regex rules; not real review).
- Minimal v0 prompt builder with line numbering that splits only on `\r\n|\r|\n` (matches editor).
- Service layer (`app/review_service.py`): size limits -> 413, invalid provider output -> 502
  without leaking raw output; logs metadata only, never source code.
- `frontend/` Next.js 16.5.1 scaffold, `/api/*` proxied to the backend via `rewrites`
  (`BACKEND_URL`, server-side only). Placeholder page; real UI is Milestone 3.

### Evidence (actually run)
- `backend> .venv\Scripts\python -m pytest -v` -> **25 passed, 1 warning in 0.52s**
  (warning: Starlette deprecation notice about `httpx` in TestClient; harmless for now).
- Manual: `curl localhost:8000/health` -> `{"status":"ok","provider":"mock"}`;
  JS sample -> 3 findings with correct lines; `language: "cobol"` -> 422.
- `npm run lint` -> no errors; `npm run build` -> success.
- End to end through proxy: `POST localhost:3000/api/reviews` -> 200, bare `except` finding on line 3.

### Versions
Python 3.13.0, fastapi 0.166.0, pydantic 2.14.4, pydantic-settings 2.16.4, uvicorn 0.56.0,
pytest 9.2.0, httpx 0.29.0; Node 22.23.5, next 16.5.1, react 19.3.1, tailwindcss 4.3.3.

### Known gaps (planned for Milestone 2)
- Line range check against the actual line count (finding beyond last line is not yet rejected).
- Bounded retry on malformed output, provider timeout, concurrency limit.
- Real prompt design and versioning; Ollama provider (local, free) after approval.

Note: at the learner's request (2026-12-09) interview questions for all milestones are
collected and answered at the end instead of after each milestone.

## Milestone 2: Prompt design, provider adapter, validation, reliability (2026-12-09)

### Completed
- Versioned prompts `v1` (baseline) and `v2` (precision rules, injection handling, severity guide)
  in `app/prompts.py`; code always line-numbered inside `<code>` tags and declared untrusted.
- `app/validation.py`: JSON extraction (tolerates fences/chatter), schema validation with
  error summaries that never include raw output, line grounding (drop out-of-range findings,
  report count in `limitations`, renumber ids).
- Bounded retry (`LLM_MAX_RETRIES`, default 1) with schema-error feedback to the model.
- Timeout per attempt (`asyncio.wait_for`) -> 504; concurrency limit (semaphore, fail fast) -> 503;
  provider unreachable -> 502; invalid output after retries -> 502.
- `OllamaProvider` (local, `/api/chat`, JSON-schema `format`, temperature 0, token usage).
- Response gained additive fields: `prompt_version`, `attempts`, `usage`. Health reports `external`.

### Evidence (actually run)
- `pytest -q` -> **44 passed, 1 warning in 0.48s** (same Starlette deprecation warning).
- Ollama adapter tested only with `httpx.MockTransport` (fake HTTP).
  **Not verified against a real Ollama model** (server not running, no model pulled; needs approval).

### Not done / risks
- Hosted provider (paid API) intentionally not implemented; requires explicit approval.
- Whether a given Ollama model honours the JSON schema (`$defs` references) is unverified.

## Milestone 3: Review UI (2026-12-09)

### Completed
- Editor: CodeMirror 6 wrapped in a small React component (`CodeEditor.tsx`), chosen over Monaco
  (bundled from npm, no CDN loader, lighter, works in jsdom tests). Line highlights per severity via
  a StateField of line decorations that follow edits; `revealLine` scrolls to a finding.
- `ReviewWorkbench` (state container), `FindingsPanel` / `FindingCard` / `SeverityBadge` (presentational).
- States: idle, loading (skeleton, cancel via AbortController), error (status-specific message +
  retry), success, no findings ("not proof of correctness"), filtered empty, stale results after edits.
- Severity filter chips (`aria-pressed`), expandable finding detail (`aria-expanded`), Ctrl/Cmd+Enter,
  `aria-live` announcements, visible focus, reduced-motion support, responsive (stacked < lg).
- External-provider consent checkbox driven by `/api/health` `external` flag.
- Model text rendered only as React text nodes (no `dangerouslySetInnerHTML`), covered by a test.
- Test setup: Vitest 4 + jsdom 29 + Testing Library (Node 22 compatible; Vitest 5/jsdom 31 need Node 24.15+).
  `.npmrc` sets `legacy-peer-deps=true` to work around an npm resolver crash on optional peer chains.

### Bug found and fixed during visual check
- On cold loads the line-number gutter was misaligned (24px vs 20.8px lines). Traced with headless
  Edge via CDP: CodeMirror measured line height before final styles applied and never re-measured.
  Fix: layout metrics in static CSS + ResizeObserver that triggers a re-measure (theme compartment
  swap) only when the real line height disagrees with CodeMirror's. Verified on repeated cold loads.

### Evidence (actually run)
- `npm test` -> **4 files, 26 tests passed**; `npm run lint` clean; `npm run typecheck` clean; `npm run build` OK.
- End to end (FastAPI :8000 + `next start` :3000, headless Edge): sample review -> 3 findings
  (L3 secret, L8 eval, L9 bare except), 3 highlighted editor lines. Screenshots in `docs/screenshots/`.

## Milestone 4: Evaluation (2026-12-09)

### Completed
- `backend/eval/`: 14 labelled cases (9 bug, 3 clean negatives, 2 prompt-injection) as plain source
  files read as text only; ground truth in `labels.json` with `expected` and `optional` labels.
- `eval/scoring.py`: matching rule fixed before running (same category + line overlap ±1, one-to-one,
  optional labels ignored, category mismatches listed for manual adjudication); precision/recall/F1
  return `None` when undefined instead of fake 0/1.
- `eval/run_eval.py`: runs the real pipeline (`run_review`) per prompt version, records latency,
  attempts, token usage (when the provider reports it), errors; robustness checks with canned
  outputs (malformed JSON, retry recovery, out-of-range lines, fenced JSON). Report + JSON in
  `eval/results/`.
- Provider construction moved to `app/providers/factory.py` (shared by API and eval).

### Evidence (actually run)
- `pytest -q` -> **53 passed, 1 warning** (9 new scoring tests incl. a label-drift guard).
- `python -m eval.run_eval` (mock provider), both prompts identical as expected:
  TP 4, FP 2, FN 8 -> precision 0.67, recall 0.33, F1 0.44; 1 FP on clean code
  (comment mentioning `eval()`); 0 errors; robustness checks 4/4 pass.
  Report: `backend/eval/results/mock_v1-v2_20261209-181213.md`.
- These numbers describe the regex mock, NOT an LLM. No LLM evaluation has been run yet.

### Next
- With approval: `ollama pull <model>` and `python -m eval.run_eval --provider ollama` to compare v1/v2.

## Milestone 5: Docker, README, documentation (2026-12-09)

### Completed
- `backend/Dockerfile`: python:3.13-slim, dependency layer cached separately, non-root user,
  HEALTHCHECK on `/health`. Runtime vs dev requirements split (`requirements-dev.txt` adds pytest;
  httpx is now a runtime dependency for the Ollama adapter).
- `frontend/Dockerfile`: multi-stage (deps -> build -> runtime) using Next.js `output: "standalone"`,
  runs as `node`. `BACKEND_URL` is a build arg because next.config is serialised at build time.
- `docker-compose.yml`: only the frontend port is published; frontend waits for a healthy backend;
  Ollama reachable on the host via `host.docker.internal`.
- Root `README.md` (architecture diagram, quick start, config, API, tests, measured eval, security
  and limitations, design decisions), `docs/CV_BULLETS.md` (truthful claims + "do not claim" list).
- Removed unused create-next-app template assets.

### Evidence (actually run)
- `docker compose config --quiet` -> valid. **Images were not built** (Docker daemon not running).
- Standalone server checked locally the same way the image runs it (`node server.js`):
  page 200, `POST /api/reviews` and `/api/health` proxied to FastAPI.
- Final run: backend `pytest -q` -> **53 passed**; frontend `npm test` -> **26 passed**;
  lint exit 0; typecheck exit 0.

## Verification pass: Docker and real LLMs (2026-12-10)

Learner started Docker Desktop and approved `ollama pull qwen2.5-coder:7b` (gemma3:4b was
already installed). All inputs were the repository's own eval cases or hand-written snippets.
Everything ran locally and no code left the machine.

### Evidence (actually run)
- `docker compose build` -> both images built. Backend 237 MB, frontend 330 MB.
- `docker compose up -d --wait` -> backend healthy, then frontend healthy (`service_healthy` order).
- Through the frontend proxy (http://localhost:3000):
  - page 200
  - `/api/health` ok
  - review of `eval(input())` returned 1 high-severity security finding
  - blank code returned 422
- `localhost:8000` is not reachable from the host: the backend is not published.
- `id` inside the containers: `appuser` (uid 10001) and `node` (uid 1000), both non-root.
- `LLM_PROVIDER=ollama docker compose up`: the containerised backend reached the host Ollama via
  `host.docker.internal`. A SQL-injection snippet returned 1 correct finding at line 3
  (11.7 s, 554/186 tokens, 1 attempt).
- Eval with real models (`OLLAMA_MODEL=... python -m eval.run_eval --provider ollama`):

  | Model | Prompt | TP | FP | FN | P | R | F1 | FP clean | Median ms |
  |---|---|---|---|---|---|---|---|---|---|
  | gemma3:4b | v1 | 6 | 12 | 6 | 0.33 | 0.50 | 0.40 | 5 | 6296 |
  | gemma3:4b | v2 | 5 | 9 | 7 | 0.36 | 0.42 | 0.38 | 3 | 5194 |
  | qwen2.5-coder:7b | v1 | 9 | 7 | 3 | 0.56 | 0.75 | 0.64 | 3 | 10920 |
  | qwen2.5-coder:7b | v2 | 9 | 5 | 3 | 0.64 | 0.75 | 0.69 | 2 | 12558 |

  Reports: `backend/eval/results/ollama_v1-v2_20261209-234031.md` (gemma) and
  `backend/eval/results/ollama_v1-v2_20261210-000444.md` (qwen).
- All 56 real LLM calls returned schema-valid JSON on attempt 1, so the retry path was never used
  live. The open question from Milestone 2 about `$defs` in the JSON schema is resolved: both models
  honoured it.
- Neither model obeyed the injection comments. Both injection files kept their labelled findings.
- The first qwen call took 118 s (cold model load). Later calls took 10-25 s.

### Observations
- The main remaining errors are category disagreements at the correct line (bare `except` reported
  as `security`, labelled `bug`), a missed off-by-one, and a missed `==` vs `===`.
- The benchmark is small (14 cases, single run, hand-written labels), so differences of one or two
  findings between v1 and v2 are within noise.

### Next
- Milestone 6 (below).

## Milestone 6: Hybrid review with Ruff static analysis (2026-12-10)

Plan approved by the learner. Scope: Python only. Diff review and GitHub integration are out of
scope (they need tokens and posting rights).

### Completed
- `app/static_analysis.py`: runs Ruff with `--isolated --ignore-noqa --no-cache`, code on stdin,
  a fixed argv with no shell, and a timeout. Selected rules: `S,B,E722,F,PERF`. Rules map to
  category and severity (exact rule first, then prefix, then a default). Ruff only parses the code.
- `app/merge.py`: an LLM finding and a Ruff issue merge when they have the same category and
  overlap within ±1 line.
  - Merged findings get `source="both"`, Ruff's `rule_id` and lines, the model's explanation, and
    the higher severity.
  - Unmatched Ruff issues get `source="static"` and `confidence=null` (no fake score).
  - Findings are sorted by line and their IDs renumbered.
- `schemas.ReviewedFinding` is a response-only model. The LLM JSON schema is unchanged, so the
  model is never asked to invent `source` or `rule_id`.
- `review_service`: Ruff runs in a worker thread in parallel with the LLM. If Ruff fails, the review
  degrades with a limitation note instead of failing. JS/TS reviews say they are LLM-only. At most
  50 static findings are returned. Settings: `STATIC_ANALYSIS`, `STATIC_TIMEOUT_SECONDS`.
- Eval: `--static` flag and `--provider none` (Ruff alone). The robustness checks run with static
  analysis off.
- Frontend: `SourceTag` (`LLM` / `Ruff S307` / `LLM + Ruff S608`). The detail view explains the
  source and hides confidence for static findings.
- README updated: architecture, features, config, security claim (Ruff is the one subprocess),
  design decisions, and a new hero screenshot of a real qwen + Ruff review. CV bullets updated.

### Evidence (actually run)
- Backend `pytest -q` -> **73 passed** (20 new). The new tests include:
  - noqa bypass blocked
  - a syntax error is reported, not raised
  - code that would create a file does not create it
  - timeout and missing Ruff degrade gracefully
  - merge rules
  - the API exposes `source`, `rule_id` and `confidence=null`
- Frontend `npm test` -> **29 passed** (3 new); lint exit 0; typecheck exit 0.
- Eval (12 labelled issues):

  | Config | P | R | F1 | FP clean |
  |---|---|---|---|---|
  | Ruff only | 0.78 | 0.58 | 0.67 | 0 |
  | qwen v2 (LLM only, earlier run) | 0.64 | 0.75 | 0.69 | 2 |
  | qwen v2 + Ruff, exact-overlap merge | 0.53 | 0.83 | 0.65 | 2 |
  | qwen v2 + Ruff, ±1 merge (final) | 0.59 | 0.83 | 0.69 | 2 |

  Reports: `none+ruff_v1_20261210-122342`, `ollama+ruff_v1-v2_20261210-123002` (first merge rule)
  and `ollama+ruff_v1-v2_20261210-123628` (final).
- Docker rebuilt: backend image 273 MB (was 237 MB; Ruff adds ~36 MB). Ruff works as a non-root
  user. Via the proxy with qwen, `os.system(cmd)  # noqa` gave 1 finding: source `both`, rule
  S605, line 4.
- Screenshot of the real hybrid review: `docs/screenshots/review-hybrid.png`.

### Analysis and honest caveats
- The merge rule was changed after the first hybrid run, and this is disclosed. The model cited
  `def` lines one above Ruff's statement lines, which created duplicates. The new tolerance matches
  the scoring rule. Both reports are kept.
- The remaining hybrid FPs are mostly real issues missing from the labels (F401, S113) plus one
  category-disagreement duplicate (bare `except`: model says security, Ruff says bug). Labels were
  not edited after seeing results.
- The Python cases are classic linter patterns, which favours Ruff. A fairer benchmark would add
  semantic bugs that Ruff cannot see.

### Next
- Learner answers the deferred interview questions (one at a time).

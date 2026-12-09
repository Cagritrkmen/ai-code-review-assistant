# Progress
- [x] Architecture approved (2026-12-09: venv + pip, git initialised, mock provider first)
- [x] Mock API (Milestone 1)
- [ ] LLM integration (Milestone 2)
- [ ] Frontend (Milestone 3)
- [ ] Evaluation (Milestone 4)
- [ ] Docker and documentation (Milestone 5)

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

### Next steps
- Learner answers Milestone 1 interview questions.
- Then Milestone 2: prompt design, provider adapter, validation, timeouts.

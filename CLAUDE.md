# Reviewer Zero

Hosted app that finds weak spots in ML security ideas, plans and test sets.
Scope: `docs/scope.md` (frozen, add nothing). Decisions: `docs/plan.md`. Blocked work: `docs/blocked.md`.

## Rules
- Code computes every number and split verdict. The LLM only explains.
- Split texts and telling words never reach an LLM, a log, a file or the chat.
- Ideas and queries are never stored or logged. Cache papers by paper ID only.
- All model calls go through `core/llm.py` (budget, zero-retention providers).
- Never read or print `.env`. Never edit `reference/`.
- Never weaken a check to pass a test. Use the milestone's fallback and note why.
- Every check returns a `ResultCard`. Name and headline live in `config/app.yaml`.
- Log exception types and code locations only, never messages (they can quote user text).

## Commands
- `uv run pytest`, `uv run ruff check .`
- `scripts/npm.sh run build` (Node lives in `.tools/`, nothing is installed system-wide)
- `uv run uvicorn reviewer_zero.api.main:app --port 8080` serves the API and `frontend/dist`

## Done
"Done when" tests pass, an independent subagent has reviewed the code, small commits.

# Working in Novel Writers AI

Novel Writers AI is a FastAPI and Next.js workspace for LangGraph-driven novel writing. Model routes live in `llm/`, workflow nodes in `graph/` and `agents/`, and database, Story Bible and vector persistence in `memory/`. Follow the Next.js instructions in `apps/frontend/AGENTS.md` when editing the frontend.

- Install with `uv sync --locked` and `npm --prefix apps/frontend ci`.
- Run `make lint`, `make test` and `make build` for changes touching the API and browser. Run `make test-e2e` for changes to job coordination or persistence.
- Use deterministic mode with isolated data directories for tests. Keep paid providers disabled unless explicitly authorized.
- Keep SQL models and Alembic migrations synchronized. Preserve older project and scene records during upgrades.
- Authorize project ownership before exposing any private record. Keep model keys, prompts, manuscripts and uploaded documents out of logs and Git.
- Preserve the shared-volume worker lock and stable checkpoint thread IDs. Treat uploaded content and model output as untrusted data.
- Record major execution and deployment changes in `docs/DECISIONS.md`.

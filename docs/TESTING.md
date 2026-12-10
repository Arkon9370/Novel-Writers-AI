# Testing

Install the locked environments with `make setup`.

```bash
make test
make test-integration
make test-e2e
make lint
make build
make typecheck
```

The Python acceptance test starts actual API and worker processes, runs the three-chapter archivist novel, checks approval and restart behavior, and parses all five exports. The browser test drives Next.js and FastAPI together using Chromium.

```bash
cd apps/frontend
npx playwright install chromium
npm run test:e2e
```

For PostgreSQL acceptance, point `DATABASE_URL` at a disposable database and run:

```bash
NOVEL_TEST_POSTGRES=1 uv run --locked pytest -q tests/test_demo_acceptance.py
```

The acceptance test enables SQL Story Bible persistence with this flag. Redis integration tests use an isolated local Redis at port 6379. They are skipped when that service is absent.

```bash
uv run --locked pytest --cov=agents --cov=apps --cov=graph --cov=memory --cov=llm --cov=exporters --cov=ingestion --cov=mcp_servers --cov-report=term-missing
make benchmark
```

The benchmark emits JSON and Markdown reports in `evaluation/runs/`. For an explicit live benchmark, configure a provider and use `uv run --locked novelwriter benchmark --live`. That command may make billable provider calls. See [TEST_REPORT.md](TEST_REPORT.md) for the measured implementation state.

## Live Ollama smoke test

With Ollama listening on loopback and the model installed, run:

```bash
NOVEL_TEST_OLLAMA=1 OLLAMA_MODEL=qwen2.5:1.5b uv run --locked pytest -s -q tests/test_ollama_live.py
```

Set `OLLAMA_BASE_URL` if Ollama uses a different loopback port. The test creates an isolated SQLite workspace and generates two scenes through the API. A compatible edit to the first scene should let both scenes return to current. A second edit contradicts an established ledger detail, stopping the recheck at scene one and keeping scene two pending. Removing the contradiction allows both scenes to return to current. The test verifies that scene two's prose and version are preserved and that each job recorded real Ollama calls. A CPU run can take several minutes.

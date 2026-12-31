# Testing

This guide lists repeatable verification commands and the environments needed for each test tier.

## Table of contents

1. [Backend and static checks](#backend-and-static-checks)
2. [Browser acceptance](#browser-acceptance)
3. [Test environment](#test-environment)
4. [Workflow checks](#workflow-checks)
5. [Live Ollama smoke test](#live-ollama-smoke-test)
6. [Related documents](#related-documents)

## Backend and static checks

Install the locked dependencies and run the checks from the repository root. [Installation and setup](../README.md#installation-and-setup)

```bash
make test
make test-integration
make test-e2e
make lint
make build
make typecheck
```

`make test-e2e` runs the Python API acceptance case against real API and worker processes in the deterministic demo. It checks review, restart recovery, scene edits, and exports. The Chromium suite has a separate command.

## Browser acceptance

1. Use an installed Playwright Chromium build, or install Chromium through the locked frontend tooling.
2. Run the browser suite. It starts its own Next.js and FastAPI servers and uses temporary demo data.

   ```bash
   cd apps/frontend
   npx playwright install chromium
   npm run test:e2e
   ```

A first-time Chromium installation requires a separate browser download. Use your installed browser cache when available.

## Test environment

| Setting | Purpose |
| --- | --- |
| `NOVEL_LLM_MODE=demo` | Uses deterministic model fixtures. |
| `NOVEL_DATA_DIR` | Keeps test data separate from a working manuscript. Acceptance fixtures create isolated directories. |
| `NOVEL_TEST_POSTGRES=1` and `DATABASE_URL` | Opt into PostgreSQL acceptance with SQL Story Bible storage. Use a disposable database. |
| Redis listener at loopback port 6379 | Enables the five tests that require a reachable Redis. They skip when it is absent. |
| `NOVEL_TEST_OLLAMA=1`, `OLLAMA_MODEL`, and optional `OLLAMA_BASE_URL` | Enables a live Ollama smoke test against an installed local model. |

```bash
NOVEL_TEST_POSTGRES=1 uv run --locked pytest -q tests/test_demo_acceptance.py
uv run --locked pytest --cov=agents --cov=apps --cov=graph --cov=memory --cov=llm \
  --cov=exporters --cov=ingestion --cov=mcp_servers --cov-report=term-missing -q
```

## Workflow checks

```bash
make benchmark
```

The benchmark writes JSON and Markdown to `evaluation/runs/` by default. Each task passes only when every named check holds, for example that a cited passage came from the uploaded document or that a resumed run did not repeat planning. The checks do not measure writing quality, and demo reports leave quality out. For an explicit live run, configure a provider and use `uv run --locked novelwriter benchmark --live`. Hosted providers can make billable calls. [Recorded deterministic results](evaluation/deterministic.md)

## Accuracy evaluation

```bash
make evaluate
NOVEL_LLM_MODE=local OLLAMA_MODEL=qwen2.5:3b make evaluate-continuity
```

These commands compare results with hand-labelled answers in `evaluation/datasets/`. The first measures reference search with words, meaning, and both. The second runs the contradiction check on scenes that contradict a character's background by name, contradict it by pronoun, or agree with it. Choose settings on the `tune` cases and quote the `held-out` cases. [Recorded results](evaluation/accuracy.md)

## Live Ollama smoke test

Install a compatible model and start Ollama on loopback before running the smoke test.

```bash
NOVEL_TEST_OLLAMA=1 OLLAMA_MODEL=qwen2.5:1.5b \
  uv run --locked pytest -s -q tests/test_ollama_live.py
```

The test creates an isolated SQLite workspace, generates two scenes, verifies a compatible edit, then tests a contradiction against an established ledger detail. It verifies that review stops at the conflict, the downstream scene remains pending, and both scenes return to Current after the correction. It also checks the model request ledger and preservation of downstream prose and version. A CPU run can take several minutes.

## Related documents

- [Test and deployment report](TEST_REPORT.md)
- [Deployment](DEPLOYMENT.md)
- [Troubleshooting](TROUBLESHOOTING.md)

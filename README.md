# Novel Writers AI

Novel Writers AI is a writing workspace that uses specialized agents to plan, draft, critique and revise a novel one scene at a time. The offline demo lets you follow that workflow, review the generated artifacts and edit the manuscript without a model server, GPU or API key.

## Run the offline demo

Use Python 3.12 through uv, Node.js 22 and npm. Install DejaVu Sans or set `NOVEL_PDF_FONT` to a Unicode TrueType font for PDF exports. WSL2 with about 4 GiB of available system memory was sufficient for the demo and its tests. Live model capacity depends on the installed model and context length.

From the repository root:

```bash
uv sync --locked
npm --prefix apps/frontend ci
NOVEL_LLM_MODE=demo NOVEL_DATA_DIR="$PWD/data/local" uv run --locked uvicorn apps.api.main:app --host 127.0.0.1 --port 8000
```

In a second terminal:

```bash
npm --prefix apps/frontend run dev
```

Open the workspace at [localhost:3000](http://localhost:3000). FastAPI exposes [OpenAPI](http://127.0.0.1:8000/docs) and [readiness](http://127.0.0.1:8000/ready). The browser uses a same-origin proxy for API requests.

Create **The City of Forgotten Memories**, choose three chapters with two scenes per chapter, and enter a premise about an archivist uncovering memory alterations. Enable planning and chapter reviews and the demo revision option. At planning review, inspect the outline and Story Bible, upload a small reference, then approve. The agent panel shows progress while the worker writes and critiques each scene. Select a scene to edit it, inspect prior versions or request a targeted rewrite. Export the current manuscript as Markdown, TXT, DOCX, PDF or EPUB.

## Workspace

![Manuscript editor in the deterministic browser demo](docs/workspace-demo.png)

## Architecture

- **Next.js and FastAPI** provide the project library, writing workspace, JSON API and job event stream.
- **LangGraph** runs specification analysis, story architecture, character and world building, research, scene planning and writing, five critics, a quality judge and bounded revision. A feedback analyzer scopes later revision requests.
- **SQLAlchemy and Alembic** manage projects, chapters, scene versions, jobs, references and provider usage in SQLite or PostgreSQL. SQLite checkpoints hold the graph's execution position.
- **Story Bible and Chroma** record characters, locations, world rules, events and threads, with project-scoped reference retrieval. The default embedding is a deterministic lexical hash. The production Compose overlay stores structured Story Bible entries in PostgreSQL.
- **MCP** provides four logical tool servers for knowledge, research, story and utilities. Local development communicates over stdio. Streamable HTTP is also tested.

See [Architecture](docs/ARCHITECTURE.md), [API and MCP](docs/API.md) and [Database](docs/DATABASE.md).

## CLI

```bash
export NOVEL_LLM_MODE=demo NOVEL_DATA_DIR="$PWD/data/cli"
project=$(uv run --locked novelwriter create "The City of Forgotten Memories" | uv run --locked python -c 'import json,sys; print(json.load(sys.stdin)["project_id"])')
uv run --locked novelwriter generate "$project" --title "The City of Forgotten Memories" --prompt "A young archivist discovers that the memories of an entire city have been deliberately altered." --chapters 3 --scenes 2
```

The command prints a novel ID and job ID. Use `novelwriter status JOB_ID` to inspect the job and `novelwriter export NOVEL_ID manuscript.epub` to export it. A job started with `--review` can advance through approvals with `novelwriter resume JOB_ID --approve`. Prefix CLI commands with `uv run --locked` when running outside the virtual environment. `novelwriter doctor` checks dependencies, configuration and MCP discovery.

## Settings and story edits

Use **Settings** to configure models, hybrid agent routing, generation defaults, budgets, reference chunking, autosave and export format. Use the sun or moon button beside **Settings** to switch themes. Close it to return to the same manuscript state. Credentials and infrastructure remain server-managed, and changes to job settings apply to jobs queued afterward.

Edit characters and world entries from **Story Bible**. Changing an earlier scene withdraws pending downstream facts while preserving the later prose and version history. **Recheck continuity** reviews saved scenes in order and stops when it finds a conflict.

## Real model providers

| Mode | Environment |
|---|---|
| Demo | `NOVEL_LLM_MODE=demo`. Offline deterministic output. |
| Ollama | `NOVEL_LLM_MODE=local`, `OLLAMA_BASE_URL` and `OLLAMA_MODEL` set to an installed model. |
| OpenAI | `NOVEL_LLM_MODE=openai`, `OPENAI_API_KEY` and `OPENAI_MODEL`. |
| Anthropic | `NOVEL_LLM_MODE=anthropic`, `ANTHROPIC_API_KEY` and `ANTHROPIC_MODEL`. |
| Hybrid | `NOVEL_LLM_MODE=hybrid`. Set `llm.providers` and `llm.routing` in `config.yaml` or a file specified by `NOVEL_CONFIG`. Every active route needs a real provider. |

Keep provider keys on the backend. The worker defaults to one job at a time. `NOVEL_MAX_MODEL_REQUESTS` and `NOVEL_MAX_MODEL_TOKENS` bound usage for API jobs. Real provider adapters require a separate live validation with your selected models. See [Deployment](docs/DEPLOYMENT.md) and [Security](docs/SECURITY.md).

## Testing and deployment

```bash
make lint
make test
make test-integration
make test-e2e
make build
make typecheck
make benchmark
```

Browser and PostgreSQL test commands are in [Testing](docs/TESTING.md). Recorded results are in [TEST_REPORT.md](docs/TEST_REPORT.md).

With a working Docker engine and Compose:

```bash
cp .env.example .env
docker compose --profile demo up --build -d
docker compose --profile demo ps
docker compose --profile demo logs
docker compose --profile demo down
```

The demo and production Compose manifests were validated locally. Container execution requires an engine, and the GitHub Actions workflow includes a container startup check. See [Deployment](docs/DEPLOYMENT.md) for the production overlay, backups and recovery.

## Scope and limitations

The deterministic demo validates integration and persistence. Its prose, quality estimates and search results cannot establish live-model writing quality. Workers and local checkpoint/vector storage currently require a shared single-host volume. Fine-grained continuity dependency analysis, real-model evaluation and deployment validation remain tracked in [Progress](docs/PROGRESS.md).

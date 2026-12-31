# Novel Writers AI

A browser and command-line workspace for planning, drafting, reviewing, and exporting novels with configurable AI agents.

## Project status

**Stage** Active development, version 0.6.0. **Last updated** December 23, 2026.

| Feature | Status | Notes |
| --- | --- | --- |
| Deterministic browser and CLI workflows | Completed | Verified in Chromium and through the API and CLI. |
| Planning, chapter, and final reviews | Completed | Review gates and restart recovery were exercised in the demo. |
| Scene editing, version history, and targeted revision | Completed | Acceptance tests verified manual edits, restores, and preservation of unrelated scenes. |
| Story Bible editing and continuity recheck | Completed | Demo and live Ollama checks verified downstream flagging, conflict stops, and recovery. |
| Reference upload, indexing, search, and MCP tools | Completed | Verified in browser and API acceptance tests. Default search combines word matching with a local MiniLM model. |
| Markdown, TXT, DOCX, PDF, and EPUB export | Completed | The API acceptance test opened or parsed all five formats. |
| Quality review, revision, and failed-job retry | Completed | Verified in Chromium and in a local Ollama run that was interrupted and resumed. |
| Contradiction detection | In Progress | Found 23 of 24 held-out contradictions with `qwen2.5:3b` and wrongly flagged 2 of 12 consistent scenes. [Results](docs/evaluation/accuracy.md) |
| Workspace settings and local Ollama | Completed | Settings and theme were tested in Chromium. Local model generation and recheck were verified with selected Qwen models. |
| OpenAI, Anthropic, live hybrid routing, and external research | In Progress | Implemented. Live hosted-provider generation and mixed-provider routing are to be confirmed. |
| Deployment and recovery operations | In Progress | Compose configuration was validated. A fresh image build, hosted deployment, and restore drill are to be confirmed. |
| Fine-grained continuity dependencies and long-manuscript validation | Planned | See the [roadmap](#roadmap) for the recorded work. |

For the test environment, scope, and observed results, see the [test report](docs/TEST_REPORT.md).

## Table of contents

1. [Project status](#project-status)
2. [Overview](#overview)
3. [Key features](#key-features)
4. [Screenshots](#screenshots)
5. [Tech stack](#tech-stack)
6. [Architecture](#architecture)
7. [Project structure](#project-structure)
8. [Prerequisites](#prerequisites)
9. [Installation and setup](#installation-and-setup)
   - [Standalone executables](#standalone-executables)
10. [Configuration](#configuration)
11. [Running the application](#running-the-application)
12. [User guide](#user-guide)
13. [API reference](#api-reference)
14. [Testing](#testing)
15. [Troubleshooting](#troubleshooting)
16. [Roadmap](#roadmap)
17. [Contributing, licence, and acknowledgements](#contributing-licence-and-acknowledgements)

## Overview

Long-form drafting requires keeping a manuscript, its outline, reference material, and character and world facts in sync. Novel Writers AI puts those artifacts in one workspace and uses a resumable generation workflow to plan, draft, critique, and revise scenes. Optional checkpoints let the author approve work as it progresses.

The workspace supports authors who want to review and edit individual scenes, and developers evaluating the generation workflow through the CLI or API. A Story Bible records starting canon and facts derived from reviewed scenes. After an earlier edit, the app can withdraw affected facts and recheck the saved manuscript in order.

The deterministic demo validates application behavior. Its fixture prose and scores cannot measure writing quality. Live output and contradiction detection depend on the selected model. The supported deployment topology uses one worker per application data volume. Long manuscripts increase checkpoint size. [Architecture and limitations](docs/ARCHITECTURE.md)

## Key features

- Generate a specification, outline, characters, world details, and multiple scenes per chapter. Select requirements, planning, chapter, or final approval checkpoints.
- Edit and save scenes, compare versions, restore an earlier version, and request a revision of a selected scene.
- Edit character and world records, then recheck continuity in manuscript order. A conflict stops the review and keeps affected later scenes pending.
- Upload TXT, Markdown, PDF, DOCX, or EPUB references and search the project-scoped index by wording or by meaning.
- Set a quality target. A revision edits the strongest draft, and a scene that still misses the target waits for your decision.
- Retry a failed generation from its last saved step.
- Use the offline demo, a local Ollama model, a configured hosted provider, or per-agent hybrid routing.
- Export the current manuscript as Markdown, TXT, DOCX, PDF, or EPUB.

## Screenshots

These 1440×900 captures use isolated fictional demo projects. The continuity conflict capture shows a saved local Ollama result.

![Project library listing the completed deterministic demo novel](docs/images/01-project-library.png)

*Project library with the generated demo manuscript.*

![Outline with a pending planning approval and chapter objectives](docs/images/04-planning-review.png)

*Planning review before scene generation continues.*

![Manuscript workspace with chapter navigation, scene prose, and version controls](docs/images/07-manuscript-editor.png)

*Scene editor with chapter navigation and save controls.*

![Story Bible showing an earlier conflict and later scenes still needing review](docs/images/13-continuity-conflict.png)

*Continuity findings and downstream scenes awaiting review.*

See the [user guide](docs/USER_GUIDE.md) for the complete capture sequence and expected results.

## Tech stack

Versions below are locked dependencies, configured service versions, or the runtime versions used in validation. The last column describes each technology's practical benefit.

### Browser and API

| Technology | Version | Used for | Why it was chosen |
| --- | --- | --- | --- |
| Node.js | 22, tested with 22.22.1 | Frontend runtime and tooling | Runs the Next.js server and build. |
| Next.js | 16.5.0 | Browser workspace and API proxy | Serves the interface and forwards requests through the same origin. |
| React | 19.2.8 | Interactive workspace | Keeps editor, review, and settings state in the browser. |
| TypeScript | 5.9.3 | Frontend implementation | Checks request types and component contracts. |
| Tailwind CSS | 4.3.3 | Frontend stylesheet tooling | Builds shared styling utilities for the workspace. |
| Python | 3.12 recommended, 3.12.16 tested | API, worker, CLI, and tools | Runs the generation workflow and document processing stack. |
| FastAPI / Uvicorn | 0.165.1 / 0.55.0 | HTTP API and ASGI server | Provides typed request handling, OpenAPI, and streaming responses. |
| Pydantic | 2.14.4 | Request and model output schemas | Validates structured data before use. |

### Workflow and storage

| Technology | Version | Used for | Why it was chosen |
| --- | --- | --- | --- |
| LangGraph | 1.2.25 | Agent workflow | Supports explicit transitions, interrupts, and checkpoint-based resumption. |
| MCP Python SDK | 2.3.0 | Knowledge, research, story, and utility tools | Shares one tool interface across local stdio and private streamable HTTP. |
| Ollama | 0.40.21 tested | Local model execution | Runs supported models locally and accepts structured output schemas. |
| SQLAlchemy / Alembic | 2.1.9 / 1.20.1 | SQL access and migrations | Supports the SQLite and PostgreSQL paths with versioned schema upgrades. |
| SQLite / PostgreSQL | SQLite 3.54.1 tested / PostgreSQL 18 in Compose | Projects, manuscripts, jobs, and preferences | SQLite supports local setup without a database server. PostgreSQL supports the production-oriented configuration. |
| ChromaDB | 1.5.9 | Reference and scene summary index | Stores searchable vectors and their project metadata. |
| Redis | 8 in Compose, 8.0.5 tested | Ancillary cache and integrations | Provides a separate optional cache for configured deployments. |

### Development and validation

| Technology | Version | Used for | Why it was chosen |
| --- | --- | --- | --- |
| uv | 0.13.12 | Python dependency management | Resolves and installs the checked-in lockfile. |
| npm | 9.2.0 tested | Frontend dependency management | Installs the checked-in frontend lockfile. |
| pytest / Playwright | 9.2.0 / 1.65.2 | Backend and Chromium checks | Exercise persistence, API behavior, and browser workflows. |
| Docker Compose | v5.8.1 used in the audit | Container profiles | Defines the API, worker, frontend, and optional services together. |

## Architecture

### Components

```mermaid
flowchart LR
    Browser[Browser workspace] --> Next[Next.js proxy]
    Next --> API[FastAPI]
    CLI[CLI] --> SQL[(SQL workspace)]
    API --> SQL
    API --> Export[Exporters]
    SQL --> Worker[Worker]
    Worker --> Graph[LangGraph and agents]
    Graph --> Models[Model router]
    Graph --> MCP[MCP tools]
    Graph --> Checkpoints[(SQLite checkpoints)]
    Graph --> Bible[(Story Bible)]
    MCP --> Index[(Chroma index)]
```

FastAPI handles browser requests, and both the CLI and API use the workspace storage and generation workflow. The worker advances jobs and saves their state independently of the browser.

### Data flow

```mermaid
flowchart TD
    Input[Premise and generation settings] --> Plan[Specification, outline, characters, and world]
    Plan --> Draft[Scene plan and draft]
    Reference[Reference uploads] --> Index[Project reference index]
    Index --> Draft
    Draft --> Critique[Critique and quality review]
    Critique -->|Revision budget available| Draft
    Critique -->|Accepted or limit reached| Saved[Saved prose and versions]
    Saved --> Facts[Scene facts and continuity]
    Saved --> Export[Manuscript export]
```

The workflow plans scenes, retrieves relevant references, and runs the configured critique loop. Saved prose and its version history supply the export. Continuity uses saved scene facts and marks affected facts for review when the author's edits change their source.

### Main request sequence

```mermaid
sequenceDiagram
    participant B as Browser
    participant A as FastAPI
    participant J as SQL job store
    participant W as Worker
    participant G as LangGraph
    B->>A: Start novel
    A->>J: Save job and preference snapshot
    A-->>B: Return novel and job identifiers
    W->>J: Claim queued job
    W->>G: Start or resume graph
    G-->>W: Save progress or request approval
    W->>J: Persist status
    B->>A: Subscribe to job events
    A-->>B: Stream job updates
    B->>A: Approve the active checkpoint
    A->>J: Queue continuation
    W->>G: Resume at the recorded checkpoint
```

The job identifier connects browser progress to a durable record. Approval uses the current checkpoint identifier, and a worker can resume from the saved graph state.

### Database relationships

```mermaid
erDiagram
    USERS ||--o{ PROJECTS : owns
    PROJECTS ||--o{ NOVELS : contains
    NOVELS ||--o{ CHAPTERS : contains
    CHAPTERS ||--o{ SCENES : contains
    SCENES ||--o{ SCENE_VERSIONS : records
    NOVELS ||--o{ GENERATION_JOBS : queues
    GENERATION_JOBS ||--o{ MODEL_REQUESTS : records
    NOVELS ||--o{ REFERENCE_DOCUMENTS : indexes
    NOVELS ||--o| STORY_BIBLES : stores
```

This diagram shows the main relational records. The SQL Story Bible row is optional. Local deployments use Story Bible files by default. Checkpoints and the Chroma index have their own storage. [Architecture](docs/ARCHITECTURE.md), [Database and recovery](docs/DATABASE.md)

## Project structure

| Path | Contents |
| --- | --- |
| `apps/frontend/` | Next.js workspace and browser acceptance tests. |
| `apps/api/`, `apps/worker.py` | API routes, authentication, settings, job execution, and continuity recheck. |
| `agents/`, `graph/`, `models/` | Agent behavior, workflow, checkpoints, and data schemas. |
| `config/`, `config.yaml`, `llm/` | Runtime settings, model routing, provider adapters, and usage. |
| `memory/`, `migrations/` | SQL persistence, Story Bible, jobs, vector search, and Alembic migrations. |
| `ingestion/`, `mcp_servers/`, `exporters/` | Reference readers, tool servers, and export formats. |
| `evaluation/`, `tests/` | Benchmark fixtures, reports, and automated tests. |
| `docs/`, `docker/` | Documentation, screenshots, and container definitions. |
| `main.py` | `novelwriter` command-line entry point. |

## Prerequisites

- Install Git, uv, and Node.js 22 with npm for a setup without Docker. [Git installation](https://git-scm.com/install/), [uv installation](https://docs.astral.sh/uv/getting-started/installation/), [Node.js downloads](https://nodejs.org/en/download)
- Use Python 3.12 for the tested path. uv can install it with `uv python install 3.12`. The package metadata allows Python 3.12 through 3.14, while the runtime audit used 3.12.
- For PDF export, install DejaVu Sans or point `NOVEL_PDF_FONT` to a readable Unicode TrueType font.
- For containers, install a Docker engine with Compose support. For browser tests, use a locally installed Playwright Chromium build or install it separately.
- The demo needs no GPU or model keys. Live Ollama needs an installed model and sufficient resources for that model and context size.

## Installation and setup

The source setup was tested on Ubuntu under WSL 2. For the tested Docker setup, see the [Docker guide](DOCKER.md). Native macOS setup is **To be confirmed**. Packaged Windows and Linux builds have a separate installation path below.

| Platform | Without Docker | With Docker |
| --- | --- | --- |
| Windows | For the source setup, install and start an Ubuntu WSL 2 distribution. Install Git, uv, Node.js 22, and npm in the distribution and run the Bash steps below there. [Install WSL](https://learn.microsoft.com/windows/wsl/install) | Use Docker Desktop with Linux containers and WSL integration, then run the Compose steps from the distribution. |
| macOS | Install Git, uv, Node.js 22, and npm, then run the shell steps below. Set `NOVEL_PDF_FONT` to a local TrueType font for PDF output. | Use Docker Desktop and run the Compose steps in a terminal. |
| Linux | Install Git, uv, Node.js 22, and npm, then run the shell steps below. On Debian or Ubuntu, `fonts-dejavu-core` supplies the default PDF font. | Use Docker Engine with the Compose plugin, or Docker Desktop, then run the Compose steps. |

### Standalone executables

When a tagged release is available, download the archive for your x64 operating system and its `SHA256SUMS.txt`. The archive includes the Python runtime, built browser assets, and a font for PDF export. Use a browser with JavaScript enabled. Plan for at least 1 GB of free disk space to download and extract the archive, plus space for workspace data. Minimum RAM is **To be confirmed**.

| Archive | Runtime target |
| --- | --- |
| `novel-writers-ai-vX.Y.Z-windows-x64-cpu.zip` | Windows x64. The workflow uses `windows-latest` for its smoke test. Minimum supported Windows version is **To be confirmed**. |
| `novel-writers-ai-vX.Y.Z-linux-x64-cpu.tar.gz` | Linux x64. The build targets Ubuntu 22.04 and its glibc 2.35 baseline. |

Both archives run the offline deterministic demo on CPU. For live local generation, install Ollama separately, install a model in Ollama, and select it in Settings. Ollama manages CPU and GPU scheduling and model storage. The standalone app has no model weights or first-run model downloads. Consult [Ollama's GPU documentation](https://docs.ollama.com/gpu) for driver and GPU requirements that apply to the Ollama installation you use.

1. Compare the downloaded archive's SHA-256 to its entry in `SHA256SUMS.txt`. If a release contains numbered `.part-*` files, verify each part before running the reassembly commands from that release's notes. The [release guide](RELEASING.md#split-archives) also documents reassembly.

   ```powershell
   Get-FileHash -Algorithm SHA256 .\novel-writers-ai-vX.Y.Z-windows-x64-cpu.zip
   ```

   ```bash
   sha256sum novel-writers-ai-vX.Y.Z-linux-x64-cpu.tar.gz
   ```

2. Extract the complete archive, then launch the executable. Keep its `_internal` directory beside it.

   ```powershell
   Expand-Archive .\novel-writers-ai-vX.Y.Z-windows-x64-cpu.zip
   cd .\novel-writers-ai-vX.Y.Z-windows-x64-cpu\novel-writers-ai
   .\novel-writers-ai.exe
   ```

   ```bash
   tar -xzf novel-writers-ai-vX.Y.Z-linux-x64-cpu.tar.gz
   cd novel-writers-ai
   ./novel-writers-ai
   ```

3. The launcher prints a loopback URL and opens it in the default browser. If the requested port is already in use, the launcher selects a free one. With no graphical session, open the printed URL in a browser that can reach that loopback interface. Stop the console build with `Ctrl+C`.

| Flag or variable | Behavior |
| --- | --- |
| `--port NUMBER`, `NOVEL_PORT` | Request a loopback port. The CLI takes precedence. The default is `8000`. Use `0` to request a free port. |
| `--no-browser` | Print the URL without opening the browser. |
| `--version` | Print the build version and exit. |
| `--device auto\|cpu\|cuda` | `auto` and `cpu` start the CPU workspace. `cuda` reports that GPU execution is configured on the Ollama service. |
| `--selftest` | Run health, static asset, MCP, demo generation, and PDF checks in a temporary workspace. Exit with status 0 on success. |

The default data directory is `%LOCALAPPDATA%\novel-writers-ai` on Windows and `~/.local/share/novel-writers-ai` on Linux. Linux uses `$XDG_DATA_HOME/novel-writers-ai` when set. This directory holds the database, checkpoints, references, vector index, Story Bible, and server-generated files. An optional `config.yaml` in the directory supplies configuration, and an explicit `NOVEL_CONFIG` takes precedence. Browser downloads use the browser's download location.

Windows SmartScreen or antivirus may flag an unsigned executable. Verify the asset checksum before trusting the binary. On Linux, a `GLIBC_* not found` error calls for a build compatible with the target distribution. The standalone browser interface does not require a system `libgl1` package on the tested Linux setup.

### Without Docker

Confirm that `git --version`, `uv --version`, `node --version`, and `npm --version` run in the selected shell before installing dependencies. Node.js should report major version 22.

1. Clone the project and change to its root. Replace `<repository-url>` with the clone URL you have access to.

   ```bash
   git clone <repository-url>
   cd Novel-Writers-AI
   ```

2. Install the locked environments.

   ```bash
   uv python install 3.12
   uv sync --locked
   npm --prefix apps/frontend ci
   ```

3. Run the [deterministic demo](#running-the-application) from the repository root.

### With Docker

1. Clone the repository as above. From its root, copy the example environment if this is a new setup.

   ```bash
   cp .env.example .env
   docker compose --profile demo config --quiet
   ```

2. Build and start the demo services, then check their status.

   ```bash
   docker compose --profile demo up --build -d
   docker compose --profile demo ps
   ```

3. Open [the local workspace](http://localhost:3000). The API readiness endpoint is `http://127.0.0.1:8000/ready`. Follow [Deployment](docs/DEPLOYMENT.md) for stop commands and other profiles.

## Configuration

The backend loads `.env` from the repository root. Use `config.yaml` for server routing and workflow defaults. The Settings dialog manages workspace preferences and snapshots them into new jobs. For precedence and profile-specific details, see [Deployment](docs/DEPLOYMENT.md#configuration-and-precedence).

| Name | Required | Default | Description |
| --- | --- | --- | --- |
| `NOVEL_LLM_MODE` | For explicit provider selection | Configured routes with a mock default. The example and base Compose profile set `demo`. | Selects demo, local Ollama, OpenAI, Anthropic, or hybrid execution. |
| `NOVEL_CONFIG` | No | `config.yaml` | Alternative server configuration file. |
| `NOVEL_DATA_DIR` | No | Paths from `config.yaml`, or `/data` in Compose | Root for local SQL, checkpoints, Story Bible, vectors, documents, and output. |
| `NOVEL_WORKER_MODE` | No | `embedded` locally or `external` in Compose | Runs the worker in the API or in a separate process. |
| `API_INTERNAL_URL` | If the backend is elsewhere | `http://127.0.0.1:8000` | Backend address used by the Next.js rewrite. Set it before building the frontend for production. |
| `API_PORT`, `FRONTEND_PORT` | No | `8000`, `3000` | Loopback host ports in Compose. |
| `DATABASE_URL` | For production-oriented Compose | SQLite URL from `config.yaml` | Sets the SQLAlchemy database connection. |
| `NOVEL_POSTGRES_PASSWORD` | For the Compose PostgreSQL service | Unset | Password supplied to the PostgreSQL container and used in the database URL. |
| `NOVEL_BIBLE_STORE` | No | File storage locally or `sql` in the production overlay | Selects SQL storage for the structured Story Bible when set to `sql`. |
| `REDIS_URL` | No for the demo | Redis settings from `config.yaml`, or `redis://redis:6379/0` in the production overlay | Optional Redis connection. |
| `NOVEL_AUTH_SECRET` | For shared access and the production overlay | Unset | Server signing secret for expiring bearer tokens. |
| `NOVEL_CORS_ORIGINS` | For additional direct API browser origins | Empty | Comma-separated allowed origins. |
| `OLLAMA_BASE_URL` | If Ollama is elsewhere | `http://localhost:11434` locally or the host gateway in base Compose | Address of the Ollama service for environment-based configuration. An explicit provider route can override it. |
| `OLLAMA_MODEL` | If local mode has no configured model ID | Unset | Installed Ollama model ID. |
| `OPENAI_MODEL`, `OPENAI_API_KEY` | For the OpenAI route unless the route supplies the model ID | Unset | Model ID and server-side provider credential. |
| `ANTHROPIC_MODEL`, `ANTHROPIC_API_KEY` | For the Anthropic route unless the route supplies the model ID | Unset | Model ID and server-side provider credential. |
| `NOVEL_LLM_CONCURRENCY` | No | `1` | Concurrent model requests per process. |
| `NOVEL_MAX_MODEL_REQUESTS`, `NOVEL_MAX_MODEL_TOKENS` | No | `400` requests, `0` tokens | Per-job provider limits. A token limit of zero disables that cap. |
| `NOVEL_MAX_ACTIVE_JOBS`, `NOVEL_MAX_REFERENCES` | No | `8` jobs, `50` references | Limits active jobs per owner and references per novel. |
| `NOVEL_WEB_RESEARCH` | To enable external search | Off | Server gate for optional web research. Set to `1` to enable it. |
| `MCP_KNOWLEDGE_SERVER_URL`, `MCP_STORY_SERVER_URL`, `MCP_RESEARCH_SERVER_URL`, `MCP_UTILITY_SERVER_URL` | For remote tool transport | Unset, uses stdio | Private streamable HTTP endpoints for the listed MCP servers. |
| `MCP_TRANSPORT`, `MCP_HOST`, `MCP_PORT` | No | `stdio`, `0.0.0.0`, `8000` | Transport and listener settings when starting an MCP tool server. |
| `NOVEL_PDF_FONT` | If the default font is unavailable | `/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf` | Unicode TrueType font for PDF exports. |
| `NOVEL_PDF_FALLBACK_FONTS` | If the system font list lacks a script you use | Fonts found through `fc-list` | Extra font files for characters the main PDF font lacks, separated by `:` (`;` on Windows). |
| `NOVEL_EMBEDDING` | No | `hybrid` | `hybrid` downloads an 80 MB MiniLM model once and searches by words and meaning. `hashing` stays offline and matches words only. |
| `NOVEL_MODEL_CACHE` | No | `~/.cache/chroma/onnx_models`, or `/data/models` in Compose | Directory for the downloaded search model. |
| `NOVEL_EVAL_DIR` | No | `evaluation/runs/` | Destination for benchmark and evaluation reports. |

Keep credentials in server-side environment settings. Configuration examples use placeholders. For test-only environment variables, see [Testing](docs/TESTING.md#test-environment).

## Running the application

1. Start the API and embedded worker from the repository root.

   ```bash
   NOVEL_LLM_MODE=demo NOVEL_DATA_DIR="$PWD/data/local" \
     uv run --locked uvicorn apps.api.main:app --host 127.0.0.1 --port 8000
   ```

2. Start the frontend in a second terminal.

   ```bash
   npm --prefix apps/frontend run dev
   ```

3. Open [the workspace](http://localhost:3000). For the API readiness check and interactive schema, open [Readiness](http://127.0.0.1:8000/ready) or [OpenAPI](http://127.0.0.1:8000/docs).

Run the CLI in the same environment to check local dependencies. The example output is an excerpt from the verified demo run.

```bash
NOVEL_LLM_MODE=demo NOVEL_DATA_DIR="$PWD/data/local" uv run --locked novelwriter doctor
```

```text
Database and migrations OK
Vector store OK
Provider mode demo
Model configuration OK
MCP knowledge OK
MCP research OK
MCP story OK
MCP utility OK
```

The [CLI workflow](docs/USER_GUIDE.md#use-the-cli) shows how to generate and export from a terminal.

## User guide

1. **Create and approve a novel.** Choose **New novel**, enter a title and premise, set the chapter and scene counts, and select review checkpoints. Choose **Generate plan**. Open **Outline** when a review pauses, save any available edits, and approve the checkpoint. The worker proceeds to the next selected checkpoint or completes the manuscript. [New novel](docs/images/02-new-novel.png), [Requirements review](docs/images/03-requirements-review.png), [Planning review](docs/images/04-planning-review.png), [Chapter review](docs/images/05-chapter-review.png), [Final review](docs/images/06-final-review.png)
2. **Edit or revise a scene.** Open **Manuscript**, select a scene, and edit its prose. Choose **Save scene** if Autosave is off. Open **Version history** to compare or restore a previous version. To revise the selected scene through the worker, enter a **Scene revision request** and choose **Regenerate this scene**. A save or restore creates a new version. [Scene editor](docs/images/07-manuscript-editor.png), [Version history](docs/images/08-version-history.png), [Targeted revision](docs/images/09-targeted-revision.png)
3. **Update canon and recheck continuity.** Open **Story Bible** and save a character or world edit. Select **Recheck continuity** after generation finishes. A reported conflict leaves affected later scenes pending. After correcting the source and rechecking, the pending list clears when there are no remaining findings. [World editor](docs/images/10-edit-world.png), [Character editor](docs/images/11-edit-character.png), [Pending review](docs/images/12-continuity-pending.png), [Conflict](docs/images/13-continuity-conflict.png), [Cleared review](docs/images/14-continuity-cleared.png)
4. **Add and search references.** Open **References**, select a supported file, choose **Upload reference**, then enter a query in **Search references** after indexing. Results show passages from the project's indexed references. [Upload](docs/images/15-reference-upload.png), [Search results](docs/images/16-reference-search.png)
5. **Monitor jobs and change defaults.** Open **Agent activity** for recorded steps. Open **Settings**, select model routes and generation defaults, and save. The next queued job uses the settings snapshot. The theme control is beside Settings. [Agent activity](docs/images/17-agent-activity.png), [Model selection](docs/images/18-model-routing.png), [Per-agent routes](docs/images/21-agent-routing.png), [Generation settings](docs/images/19-generation-settings.png)
6. **Export and reopen.** Select a format in **Export format**, choose **Export**, then use the project library to reopen the manuscript. The download uses the latest saved prose. [Export](docs/images/20-export.png), [Project library](docs/images/01-project-library.png)

See [Writing a novel](docs/USER_GUIDE.md) for the complete workflows and expected results.

## API reference

Use the versioned backend routes under `/api/v1` for integrations. FastAPI also serves unversioned routes for compatibility, and the browser uses the frontend `/api` proxy. The interactive reference is at `/docs` on the backend.

| Workflow | Main routes |
| --- | --- |
| Create a project and start generation | `POST /api/v1/projects`, `POST /api/v1/novels` |
| Read a novel and its chapters | `GET /api/v1/novels/{id}`, `GET /api/v1/novels/{id}/chapters` |
| Control and follow a job | `GET /api/v1/jobs/{id}`, `POST /api/v1/jobs/{id}/control`, `GET /api/v1/jobs/{id}/events` |
| Edit canon and recheck continuity | `PUT /api/v1/novels/{id}/story-bible/world`, `PUT /api/v1/novels/{id}/story-bible/characters/{character_id}`, `POST /api/v1/novels/{id}/continuity/recheck` |
| Download a manuscript | `GET /api/v1/novels/{id}/export/{format}` |

See [API and MCP](docs/API.md) for route families, request examples, access controls, and tool transport.

## Testing

Run the backend suite, API acceptance test, and static checks from the repository root.

```bash
make test
make test-integration
make test-e2e
make lint
make build
make typecheck
```

Run the browser suite after installing Chromium for Playwright.

```bash
npm --prefix apps/frontend run test:e2e
```

Run `make benchmark` to check the workflow with the demo provider. Run `make evaluate` to measure reference search, and `make evaluate-continuity` to measure contradiction detection with your configured model. A fresh browser install, container image build, or model download may need substantial bandwidth. The [testing guide](docs/TESTING.md) covers browser installation, PostgreSQL, Redis, and opt-in live Ollama checks. The [test report](docs/TEST_REPORT.md) separates fresh audit results from historical tests.

## Troubleshooting

| Symptom | First check |
| --- | --- |
| Workspace cannot reach the API | Check `/ready` on the backend and verify `API_INTERNAL_URL`. |
| Job stays queued | Verify that an embedded worker is enabled or start the external worker against the same storage. |
| Ollama model is unavailable | Verify the selected model is installed and that the worker can reach the Ollama endpoint. |
| PDF export fails | The message lists any characters that no installed font covers. Install a font for that script or set `NOVEL_PDF_FALLBACK_FONTS`. |
| Compose cannot connect | Check `docker info` and the active Docker context. |

See the [troubleshooting guide](docs/TROUBLESHOOTING.md) for diagnostics and recovery steps.

## Roadmap

1. Verify a fresh container build and startup, hosted HTTPS, and backup restoration.
2. Verify live hosted models and hybrid routing with authorized credentials and budgets.
3. Expand interruption, invalid-provider-output, and deployment-specific authorization coverage.
4. Assess embedded ChromaDB advisories before a shared deployment.
5. Validate long-manuscript resource use and improve continuity dependency tracking and chapter-level revision.

See [Development plan](docs/DEVELOPMENT_PLAN.md) and [Progress](docs/PROGRESS.md) for current and historical scope.

## Contributing, licence, and acknowledgements

### Contributing

1. Create a branch for the change.
2. Use the deterministic demo and isolated test data when validating it.
3. Run the relevant [checks](docs/TESTING.md) and include the results in the proposed change.

A formal contribution policy is **To be confirmed**.

### Licence

Released under the [MIT License](LICENSE).

### Acknowledgements

The frontend was bootstrapped with [create-next-app](https://nextjs.org/docs/app/api-reference/cli/create-next-app). The tool interfaces use the [Model Context Protocol](https://modelcontextprotocol.io). See the [frontend documentation](apps/frontend/README.md) for the original framework references. Additional project credits are **To be confirmed**.

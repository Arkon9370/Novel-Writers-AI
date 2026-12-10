# Initial repository audit

This document preserves the repository's starting baseline for comparison with the current implementation.

## Table of contents

1. [Audit environment](#audit-environment)
2. [Initial findings](#initial-findings)
3. [Related documents](#related-documents)

## Audit environment

The audit began on branch `Arka/development` at `56702e2` with a clean worktree. WSL2 exposes 3.8 GiB of RAM and a GeForce RTX 4050 with 6 GiB VRAM. Python 3.12.16, uv 0.13.12 and Node 22.22.1 are available. Docker, Redis, PostgreSQL and Ollama executables are absent from PATH. Baseline results are tracked in [TEST_REPORT.md](TEST_REPORT.md).

## Initial findings

| Area | Initial implementation and gaps |
|---|---|
| Packaging | A requirements file installs the backend under Python 3.12. No root package metadata, lock, CI or Git ignore exists. The README's script path and grouped test directories do not exist. |
| Workflow | The graph runs requirement analysis, architecture, two character nodes, research, one scene per chapter, five critics, judging and bounded revision. SQLite checkpoints support CLI resume. There is no dedicated world builder, approval node or API resume. Checkpoints contain all generated prose. |
| Models | Mock and Ollama providers are routed by role. The mode environment override does nothing. Cloud adapters, budgets and request telemetry are absent. |
| Persistence | SQLAlchemy records projects, novels, chapters, scenes and some agent data. Schema creation uses create_all. SQL scene rows overwrite prose and keep only a version counter. JSON Story Bible writes can race and append duplicate timeline facts. |
| Jobs | Per-request daemon threads require Redis for locks and polling. Job records expire and cannot recover after process termination. Feedback rewrites every scene row, increments unrelated versions and leaves the graph snapshot stale. |
| API and frontend | A single-page Next.js client creates and polls one novel. API routes do not authenticate callers, enforce ownership or provide reference uploads. The client calls a separate origin without CORS configuration. |
| MCP and RAG | Four real MCP SDK servers support stdio and streamable HTTP. The client lifecycle and persistent paths need verification. Knowledge document lookup is explicitly incomplete. Research workflow uses uploaded document retrieval when IDs are present and does not invoke public search. Chroma uses deterministic lexical hashing by default. EPUB input and upload lifecycle are absent. |
| Export and evaluation | Markdown exists. TXT, DOCX, PDF and EPUB are absent. Benchmark fixtures and reports exist, with historical results needing an independent rerun. |
| Deployment | Images and Compose exist. PostgreSQL and Redis are exposed publicly, Redis host configuration does not reach the API, and the checkpoint volume does not match the configured database path. There is no worker service or validated local startup. |
| Security | Identifier-based routes are unauthenticated. MCP servers must remain private. File paths, parser bounds, manuscript privacy and checkpoint deserialization need hardening before hosting. |

The existing test files cover the graph, selective feedback, benchmark runner, Chroma, MCP, SQL and Redis. The original API flow test skips without Redis. Browser coverage, multi-user isolation and worker recovery coverage are missing.

## Related documents

- [Development plan](DEVELOPMENT_PLAN.md)
- [Progress](PROGRESS.md)
- [Test and deployment report](TEST_REPORT.md)

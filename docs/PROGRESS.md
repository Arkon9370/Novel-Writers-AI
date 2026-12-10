# Progress

| Milestone | Status |
|---|---|
| Audit and foundation | Initial audit and baseline recorded. Python and frontend dependencies lock. Local startup and CLI verified. |
| Agents and workflow | World Agent, multi-scene planning, quality loop and persisted review gates exercise the deterministic graph. |
| Persistence, RAG and MCP | Scene versions, raw and indexed references, Story Bible entities, SQLite checkpoints and SQL jobs persist across restarts. PostgreSQL Story Bible and MCP stdio/HTTP tested. |
| API and worker | Versioned API, owner authorization, streaming, pause/resume, staged requirement and outline edits, deletion and a single-host worker are integrated. |
| Browser workspace | Creation, project navigation, reviews, uploads, editor, autosave, history/restore and export surfaces are connected. The Chromium acceptance test passed. |
| Exports and benchmark | Markdown, TXT, DOCX, PDF and EPUB validated. Deterministic evaluation completed all six tasks. |
| CI and Compose | Workflows and profiles are present. Local Compose syntax passed. Image build and container startup are blocked by the Docker engine and rootless mapping on this host. |
| Deployment and real models | Live Ollama/OpenAI/Anthropic tests, hosted deployment and infrastructure recovery drills remain open. |

## Remaining release work

1. Run the Compose startup check on a host with a working engine. Use the same profiles from [Deployment](DEPLOYMENT.md), verify backup/restore and record the evidence.
2. Verify an installed Ollama model. Run cloud validation only with authorized credentials and budgets.
3. Resolve or explicitly assess the upstream ChromaDB advisory findings before a shared deployment. Keep the embedded-only boundary while retaining existing Chroma data.
4. Expand invalid provider output, cancellation during generation, repeated worker interruption and production-specific authorization tests.
5. Externalize completed prose from large checkpoints and validate long-form resource use.
6. Extend chapter-level revision and review operations. The workspace now supports editing world and character records, replaying downstream continuity, and configuring models and generation defaults in an overlay.

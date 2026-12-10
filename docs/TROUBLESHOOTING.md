# Troubleshooting

Use these checks to identify common setup, job, model, and export issues.

## Table of contents

1. [Start with health checks](#start-with-health-checks)
2. [Symptoms and checks](#symptoms-and-checks)
3. [Related documents](#related-documents)

## Start with health checks

1. From the repository root, check backend readiness on the configured port.

   ```bash
   curl --fail --silent http://127.0.0.1:8000/ready
   ```

2. Run the CLI with the same environment as the application.

   ```bash
   uv run --locked novelwriter doctor
   ```

3. For Compose, inspect the service state and logs.

   ```bash
   docker compose --profile demo ps
   docker compose --profile demo logs
   ```

## Symptoms and checks

| Symptom | Check |
| --- | --- |
| Workspace cannot reach the backend | Check `/ready` and the proxy target in `API_INTERNAL_URL`. Set the target before starting development or building the production frontend. |
| Job stays queued | Check `NOVEL_WORKER_MODE`. With `external`, run `uv run --locked python -m apps.worker` against the same database and application data directory. |
| Approval is stale | Refresh job state and use the current approval. |
| Scene edit conflicts with a newer version | Reload the scene to view the current version before applying your changes. |
| Continuity stops on a conflict | Inspect the two quoted passages, correct the contradictory prose or canon, then rerun continuity. |
| Ollama calls fail | Check reachability, the installed model ID, the worker's memory headroom, and the configured timeout. |
| Indexed document returns no results | Check indexing status and try terms from the source. Default embeddings use lexical overlap. |
| PDF export fails | Set `NOVEL_PDF_FONT` to a readable TrueType font that covers the manuscript's characters. |
| Redis tests skip | Start an isolated Redis listener on localhost port 6379. Deterministic writing uses the SQL job queue. |
| Compose cannot reach an engine | Check `docker info` and the active Docker context before rerunning Compose. |

## Related documents

- [Configuration](../README.md#configuration)
- [Deployment](DEPLOYMENT.md)
- [Writing a novel](USER_GUIDE.md)

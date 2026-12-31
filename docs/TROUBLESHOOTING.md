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
| Generation failed | Reopen the novel to read the cause. Fix it, then choose **Retry** to continue from the last saved step. |
| A job waits at a quality review | The scene missed its target after the last revision. Accept it, ask for another revision, or end the job. Lower the target or choose **Keep the best draft and flag it** in Settings if this happens often with a small model. |
| Ollama calls fail | Check reachability, the installed model ID, the worker's memory headroom, and the configured timeout. |
| Indexed document returns no results | Check indexing status and try terms from the source. A large upload is searchable by words at once and by meaning after background indexing. If the log says semantic search is unavailable, check network access for the one-time model download. |
| PDF export fails | The message lists the characters that no installed font covers. Install a font for that script, or set `NOVEL_PDF_FONT` or `NOVEL_PDF_FALLBACK_FONTS`. |
| Redis tests skip | Start an isolated Redis listener on localhost port 6379. Deterministic writing uses the SQL job queue. |
| Compose cannot reach an engine | Check `docker info` and the active Docker context before rerunning Compose. |

## Related documents

- [Configuration](../README.md#configuration)
- [Deployment](DEPLOYMENT.md)
- [Writing a novel](USER_GUIDE.md)

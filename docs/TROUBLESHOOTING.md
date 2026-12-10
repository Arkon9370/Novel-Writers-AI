# Troubleshooting

| Symptom | Check |
|---|---|
| Workspace fails to load | Check API readiness and the Next.js backend address. Set `API_INTERNAL_URL` before starting or building Next.js. |
| Job stays queued | Check `NOVEL_WORKER_MODE`. For `external`, run `uv run --locked python -m apps.worker` with the same SQL and data-volume settings. |
| Approval is stale | Reload the workspace and use the currently visible approval. |
| Ollama calls fail | Verify the host address and install or select the configured model. Check `novelwriter doctor` and your platform memory limits. |
| No reference results | Check index status and try a query using terms from the document. Default embeddings perform lexical matching. |
| PDF export fails | Set `NOVEL_PDF_FONT` to a readable TrueType font covering the manuscript's characters. |
| Redis tests skip | Run an isolated Redis instance on localhost port 6379. Normal deterministic writing uses the SQL job queue. |
| Compose cannot connect | Start a permitted Docker engine and verify its context before retrying the same Compose command. |

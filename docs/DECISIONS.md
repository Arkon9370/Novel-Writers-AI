# Decisions

- Preserve the LangGraph graph, SQLAlchemy schema, Next.js client and MCP tools. Extend the existing interfaces and retain legacy CLI flags and unversioned HTTP routes.
- Store queue state and scene versions in SQL. Use one worker per shared-volume application deployment and keep graph checkpoints in SQLite. This supports restart and local validation on modest hardware; distributed scheduling requires another locking and checkpoint architecture.
- Use LangGraph interrupt IDs for review decisions. Store staged review changes with the job and apply them when that interrupt resumes.
- Render downloads from current SQL scenes so exports reflect manual edits, restores and completed revisions. The legacy CLI keeps its Markdown output under a per-thread path.
- Keep MCP tools private and use stdio by default. Use PostgreSQL for structured Story Bible records in the production overlay and retain the existing embedded Chroma index.
- Keep deterministic writing explicit. OpenAI, Anthropic, Ollama and hybrid routes use configured models and credentials. Report real calls and token usage where providers supply counters.
- Use a same-origin frontend proxy and project-scoped bearer authorization for shared deployments. Provider credentials remain on backend services.
- Upgrade Next.js from 16.3.2 to 16.5.0 and refresh the dependency lock to remove the npm findings reported against the original dependencies.
- Treat a prose or canon change as a continuity dependency boundary. Withdraw facts from affected scenes and their search summaries, preserve their manuscript versions, and expose an explicit recheck that rebuilds facts from saved prose. A conflict stops the replay before it can establish later facts on an unresolved premise.
- Store operator-safe workspace preferences by owner. Capture them in each API job and keep infrastructure and secrets deployment-managed. Open and close the settings dialog independently of the mounted manuscript.

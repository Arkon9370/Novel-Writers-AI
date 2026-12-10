# API and MCP

FastAPI serves the canonical versioned API under `/api/v1` and retains unversioned routes for compatibility. View `/docs` for input and response schemas. Browser calls go through a Next.js rewrite to the backend. Additional origins can be configured with `NOVEL_CORS_ORIGINS`.

| Resource | Operations |
|---|---|
| `/projects` | Paginated listing, create, detail, rename and delete. |
| `/novels` | Start generation with an optional title, genre, scene/chapter targets and approval stages. |
| `/novels/{id}` | Specification, outline, activity and active job. |
| `/novels/{id}/specification`, `/novels/{id}/outline` | View artifacts and edit the active review draft using its approval ID. |
| `/novels/{id}/chapters` | Ordered chapters with scene identifiers and current prose versions. |
| `/novels/{id}/scenes/{scene_id}` | Edit with an expected version, read history, restore and regenerate. |
| `/novels/{id}/documents` | Multipart upload, list, search, reindex and delete references. |
| `/novels/{id}/story-bible` | Character records, locations, rules, factions, events and plot threads. |
| `/novels/{id}/feedback` | Submit a revision request routed by the feedback analyzer. |
| `/novels/{id}/export/{format}` | Download Markdown, TXT, DOCX, PDF or EPUB. Repeat `chapter` to select chapters. |
| `/jobs/{id}` | Durable state, controls, SSE event stream and per-agent provider usage. |
| `/health`, `/ready`, `/settings` | Liveness, SQL readiness and public execution mode. |

Approvals require the current `approval_id` returned by the job. Actions are sent to `POST /jobs/{id}/control`. Pause and cancel are cooperative at node boundaries. Project deletion rejects active jobs and removes records, files, derived vectors and checkpoints. The request ID is available in `X-Request-ID`.

## MCP tools

| Server | Responsibility |
|---|---|
| Knowledge | Project-scoped reference search, exact document lookup and narrative summary search. |
| Story | Character, location, timeline and plot-thread queries and fixed, schema-validated updates. |
| Research | Optional web, news, article, blog and book queries. Search excerpts are labeled unverified. |
| Utility | Deterministic counts, reading time, scene-length checks and outline validation. |

MCP stdio uses the same Python interpreter as the worker. A private streamable HTTP endpoint can be configured with `MCP_<NAME>_SERVER_URL` and a server started with `MCP_TRANSPORT=streamable-http`. Upload retrieval uses structured MCP responses and can fall back to the project index. Keep the tool endpoints private, since HTTP transport alone supplies no user authorization.

## Story Bible edits and preferences

- `PUT /novels/{id}/story-bible/world` updates world rules, locations, factions and history.
- `PUT /novels/{id}/story-bible/characters/{character_id}` updates a character profile using its existing ID. The Story Bible response exposes editable starting profiles separately from their derived scene states.
- `POST /novels/{id}/continuity/recheck` queues a review of saved prose in manuscript order. The result updates fact provenance and reports conflicts without creating manuscript versions.
- `GET /preferences` and `PUT /preferences` manage the authenticated owner's workspace settings, or the shared local profile in local-only mode. `GET /preferences/models/{provider}` lists model IDs from a configured provider. Job payloads capture preferences at queue time. Credentials stay on the server.

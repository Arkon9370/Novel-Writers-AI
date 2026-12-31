# API and MCP reference

Use this reference to integrate with the workspace API and configure the application’s Model Context Protocol tools.

## Table of contents

1. [Access and conventions](#access-and-conventions)
2. [Workspace endpoints](#workspace-endpoints)
3. [Job controls and streaming](#job-controls-and-streaming)
4. [Example request](#example-request)
5. [MCP tools](#mcp-tools)
6. [Related documents](#related-documents)

## Access and conventions

Use `/api/v1` on the FastAPI server. The unversioned backend routes are retained for compatibility. The frontend's `/api` rewrite forwards to those unversioned routes. Open `/docs` on the backend for OpenAPI request and response schemas. Use `X-Request-ID` to correlate a response with server diagnostics.

Local-only mode trusts the operator. In a shared deployment, send an owner bearer token in the authorization header. The API checks ownership before exposing project content, and it returns `404` for an inaccessible project. [Security and privacy](SECURITY.md)

## Workspace endpoints

Paths in this table are relative to `/api/v1`.

| Path | Methods and behavior |
| --- | --- |
| `/health`, `/ready`, `/settings` | `GET` for liveness, SQL readiness, and public mode or authentication status. |
| `/projects` | `GET` lists projects using `offset` and `limit`. `POST` creates a project with `project_name`. |
| `/projects/{project_id}` | `GET` reads a project, `PATCH` renames it, and `DELETE` removes its workspace data. Active jobs block deletion. |
| `/novels` | `POST` starts a novel with `project_id`, `prompt`, and optional generation targets and review stages. |
| `/novels/{id}` | `GET` returns the specification, outline, activity, and active job. |
| `/novels/{id}/specification`, `/novels/{id}/outline` | `GET` reads these artifacts. `PATCH` stages edits for the matching review from `approval_id` and `values`. |
| `/novels/{id}/chapters` | `GET` returns ordered chapters and saved scenes with their versions. |
| `/novels/{id}/scenes/{scene_id}` | `PATCH` edits prose using the expected version. |
| `/novels/{id}/scenes/{scene_id}/versions`, `/novels/{id}/scenes/{scene_id}/restore` | `GET` reads history. `POST` to the restore path accepts `version` and `restore_version`. |
| `/novels/{id}/feedback`, `/novels/{id}/scenes/{scene_id}/regenerate` | `POST` submits `text` feedback. The second route targets a scene explicitly. |
| `/novels/{id}/story-bible` | `GET` returns editable starting character profiles and derived story facts separately. |
| `/novels/{id}/story-bible/world`, `/novels/{id}/story-bible/characters/{character_id}` | `PUT` saves world fields or a character profile. The character payload uses the existing ID. |
| `/novels/{id}/continuity/recheck` | `POST` queues review of pending scenes in order. It updates fact provenance and continuity statuses while preserving scene versions. |
| `/novels/{id}/documents` | `GET` lists references and `POST` accepts a multipart upload in the `file` field. |
| `/novels/{id}/documents/search` | `GET` searches references using `q` and optional `limit`. |
| `/novels/{id}/documents/{document_id}`, `/novels/{id}/documents/{document_id}/reindex` | `DELETE` removes a reference. `POST` to the reindex path rebuilds its index. |
| `/novels/{id}/export/{format}` | `GET` downloads `markdown`, `txt`, `docx`, `pdf`, or `epub`. Repeat `chapter` to select chapters. |
| `/preferences`, `/preferences/models/{provider}` | `GET` and `PUT` on preferences read or save workspace settings. `GET` on the model path lists provider model IDs. |

## Job controls and streaming

| Path | Behavior |
| --- | --- |
| `GET /jobs/{id}` | Reads the durable status and current detail. |
| `POST /jobs/{id}/control` | Accepts `pause`, `resume`, `cancel`, `approve`, `reject`, `revise`, or `retry` as `action`. Use the current `approval_id` for an approval, rejection, or revision. `revise` applies to a `quality` review and takes an optional `note`. `retry` requeues a failed generation from its last checkpoint with the current preferences. |
| `GET /jobs/{id}/events` | Streams status changes and keepalives as server-sent events. The stream ends when the job reaches a terminal, paused, or approval state. |
| `GET /jobs/{id}/usage` | Returns recorded provider usage grouped by agent. |

Pause and cancel are cooperative. If a control is rejected because its approval is stale, read the job again and use its current state.

## Example request

Create a project in a local demo on the default loopback port. The response supplies `project_id` for a later generation request.

```bash
curl --fail-with-body --request POST \
  --header 'Content-Type: application/json' \
  --data '{"project_name":"Archive demo"}' \
  http://127.0.0.1:8000/api/v1/projects
```

## MCP tools

| Server | Responsibility |
| --- | --- |
| Knowledge | Project-scoped reference search, document lookup, and narrative summary search. |
| Story | Character, location, timeline, plot-thread, and validated story updates. |
| Research | Optional web, news, article, blog, and book queries. Returned search excerpts are marked unverified. |
| Utility | Word counts, reading time, scene-length checks, and outline validation. |

The default stdio clients start tools with the worker's Python interpreter. For private streamable HTTP, start a tool server with `MCP_TRANSPORT=streamable-http` and set the corresponding `MCP_<NAME>_SERVER_URL` on the application services. Keep those endpoints private. Reference retrieval uses structured responses and can fall back to the project index.

## Related documents

- [Architecture](ARCHITECTURE.md)
- [Configuration](../README.md#configuration)
- [Security and privacy](SECURITY.md)

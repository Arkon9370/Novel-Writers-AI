# Design decisions

This record collects the implementation decisions and rationales already documented for the workspace.

## Table of contents

1. [Application and workflow](#application-and-workflow)
2. [Storage and worker](#storage-and-worker)
3. [Provider and access boundaries](#provider-and-access-boundaries)
4. [Continuity and preferences](#continuity-and-preferences)
5. [Quality gate and revision](#quality-gate-and-revision)
6. [Reference search](#reference-search)
7. [Workflow tools](#workflow-tools)
8. [Standalone distribution](#standalone-distribution)
9. [Related documents](#related-documents)

## Application and workflow

| Decision | Rationale or consequence |
| --- | --- |
| Extend the LangGraph graph, SQLAlchemy schema, Next.js workspace, and MCP tools | Preserve existing interfaces, legacy CLI flags, and unversioned API compatibility. |
| Identify approvals by LangGraph interrupt | Apply staged changes to the correct review when it resumes. |
| Render exports from current SQL scenes | Downloads reflect manual edits, restored versions, and completed revisions. The legacy CLI retains its per-thread Markdown output. |
| Upgrade Next.js to 16.5.0 and refresh the lockfile | Address findings recorded against the earlier dependencies. |

## Storage and worker

Job control and scene history use SQL. One worker runs per shared application volume, and graph checkpoints remain in SQLite. This topology supports restart and local validation on modest hardware. Distributed job processing would require a different locking and checkpoint design.

Production-oriented Compose stores the structured Story Bible in PostgreSQL and uses the embedded Chroma index. MCP tools are private and use stdio by default.

## Provider and access boundaries

The demo is explicitly deterministic. Real modes use configured providers and credentials. The worker reports provider calls and received token counts when available. Shared mode uses a same-origin frontend proxy and owner-scoped bearer authorization. Provider credentials remain on backend services.

## Continuity and preferences

A prose or canon edit withdraws affected scene facts and search summaries while preserving manuscript versions. Recheck reconstructs facts from saved prose and stops at a confirmed conflict before it establishes later facts.

Workspace preferences belong to an owner or shared local profile. Jobs snapshot those preferences at queue time. Deployment configuration controls infrastructure and secrets. The settings overlay can be opened and closed independently of the mounted editor.

## Quality gate and revision

| Decision | Rationale or consequence |
| --- | --- |
| Give the writer its earlier draft and keep the strongest attempt | A revision edits the scene. A weaker attempt cannot replace a better one. |
| Pause for the author when a scene misses its target after the last revision | The gate has to stop something to be a gate. `quality_gate: flag` keeps unattended runs moving and marks the scene. |
| Let only a verified contradiction or a very short scene count as critical | Model opinions about severity are unreliable. They stay advisory. |
| Ask two differently worded questions before confirming a contradiction | The earlier single question flagged 7 of 10 consistent sentences with a 3B model. A false alarm now blocks a scene, so both answers must agree. |
| Compare words in the singular, check listed facts one at a time, and ask the second question when a directly related pair is called unrelated | A live recheck missed "left hand" against "both hands" and blamed a bundled list of facts instead. |
| Run Ollama critics at temperature 0 unless the author sets one | The same sentence received different verdicts at the default temperature. |
| Require two different people as protagonist and antagonist | Characters are stored by name, so a repeated name used to overwrite the first profile. |
| Requeue a failed generation from its checkpoint | A timeout no longer ends a novel. The retry uses current settings because a different model or timeout is often the fix. |

## Reference search

The word index keeps its original collection and is written during the upload. A background thread adds MiniLM vectors in a second collection, because embedding a long book takes longer than a request should. Results merge both rankings. Existing projects need no migration, and search still works without the model.

## Workflow tools

The plot critic reads open threads through the story MCP server. The style critic checks scene length and the outline check runs through the utility server. Each call falls back to the same function in process when a server cannot start.

## Standalone distribution

The release workflow builds one native one-directory package per operating system. FastAPI serves the static Next.js export and the existing browser API on one loopback port. The source and Docker configurations keep the existing Next.js proxy. MCP still uses stdio and the packaged executable starts the selected tool server in a child process. Workspace lock files use Windows byte-range locks or the existing POSIX `flock` according to the operating system.

Model execution remains a provider responsibility. The archive includes the deterministic demo and no model weights. Local live CPU and GPU inference both use a separately configured Ollama service. See the [release guide](../RELEASING.md) for build and verification procedures.

## Related documents

- [Architecture](ARCHITECTURE.md)
- [Database and recovery](DATABASE.md)
- [Development plan](DEVELOPMENT_PLAN.md)

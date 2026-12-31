# Architecture

This document describes how the browser, API, worker, agent workflow, and storage cooperate to generate and review a manuscript.

## Table of contents

1. [Components](#components)
2. [Data flow](#data-flow)
3. [Review and continuity sequence](#review-and-continuity-sequence)
4. [Design decisions](#design-decisions)
5. [Deployment and limitations](#deployment-and-limitations)
6. [Related documents](#related-documents)

## Components

| Component | Responsibility |
| --- | --- |
| Browser and Next.js | Project library, generation form, workspace, approvals, settings, and same-origin API proxy. |
| FastAPI | Validates requests, authorizes owners, queues work, streams job updates, and serves exports. |
| Worker and LangGraph | Claim durable jobs, run or resume the graph, and persist scenes and review state. |
| Model router | Chooses mock, Ollama, OpenAI, or Anthropic by effective mode and role. Structured model output is validated against application schemas. |
| MCP tools | Provide fixed knowledge, story, research, and utility operations via stdio or private streamable HTTP. |
| SQL and SQLite checkpoints | Store projects, manuscripts, job control, usage, and the graph's resume position. |
| Story Bible and Chroma | Track canonical character and world facts and index reference passages and scene summaries. Search merges a word index with MiniLM vectors that a background thread adds. |

See the [system diagram](../README.md#components) for connections between these components.

## Data flow

1. The API accepts a premise, optional generation inputs, and review stages. It snapshots workspace preferences in the queued job.
2. The worker writes the specification, outline, characters, and world details, then pauses at a selected planning checkpoint when applicable.
3. For each scene, the graph retrieves relevant material, plans and drafts prose, runs critics and the quality judge, and can revise within its configured caps. A revision edits the strongest draft. A scene that still misses its target pauses for the author, or is flagged when `quality_gate` is `flag`.
4. The worker saves scenes and fact provenance. Criticism runs sequentially, and the writer receives bounded summaries, relevant canon and research, and the current scene plan.
5. A completed export reads the current saved scene versions. Version history remains available after edits and restores.

The [main data-flow diagram](../README.md#data-flow) shows the feedback loop, and the [database diagram](../README.md#database-relationships) shows the main persistent records.

## Review and continuity sequence

```mermaid
sequenceDiagram
    participant A as Author
    participant API as FastAPI
    participant B as Story Bible
    participant W as Continuity worker
    A->>API: Save scene or canon edit
    API->>B: Invalidate affected facts
    API-->>A: Return saved edit and review status
    A->>API: Request continuity recheck
    API->>W: Queue review from saved prose
    W->>B: Read canon and current earlier facts
    alt Confirmed contradiction
        W->>B: Record conflict at the scene
        W-->>A: Finish with later affected scenes pending
    else Compatible scene
        W->>B: Record current facts and source version
        W->>W: Continue to the next pending scene
    end
```

Continuity withdraws invalidated facts and search summaries while retaining manuscript versions. The worker checks passages about named characters against relevant background facts before checking broader canon candidates. Recorded conflicts include evidence from both sources. Rechecking updates derived facts and review statuses.

## Design decisions

- The API and CLI share the persisted workspace and generation workflow.
- Generation checkpoints use stable LangGraph thread and interrupt identifiers.
- Job state and scene history are durable SQL records. SQLite holds graph checkpoints, and the Story Bible can use local files or SQL storage.
- The deterministic demo uses fixed structured fixtures to test workflow and persistence behavior.

See [Decisions](DECISIONS.md) for recorded rationale.

## Deployment and limitations

The default local setup runs the worker inside the API. Compose separates them and mounts the same application volume. Keep tool servers private. The production overlay uses PostgreSQL for SQL and the structured Story Bible, with Redis available for ancillary integration.

This design requires a single worker on a shared host volume. The graph retains completed prose for CLI and selective regeneration compatibility, increasing checkpoint size for long books. Continuity review proceeds in manuscript order and depends on model judgment. Hosted deployment and recovery remain **To be confirmed**. [Deployment](DEPLOYMENT.md)

## Related documents

- [README architecture](../README.md#architecture)
- [Database and recovery](DATABASE.md)
- [API and MCP](API.md)
- [Test and deployment report](TEST_REPORT.md)

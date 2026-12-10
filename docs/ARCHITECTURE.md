# Architecture

```mermaid
flowchart LR
    Browser --> Next[Next.js workspace]
    Next --> API[FastAPI]
    API --> SQL[(Projects, jobs and manuscripts)]
    SQL --> Worker
    Worker --> Graph[LangGraph]
    Graph --> Checkpoints[(SQLite checkpoints)]
    Graph --> Agents
    Agents --> Router[Model router]
    Agents --> MCP[MCP tools]
    MCP --> Chroma[(Chroma reference and scene index)]
    Graph --> Bible[Story Bible]
    API --> Export[Manuscript exporters]
```

```mermaid
flowchart TD
    R[Requirements] --> P[Outline, characters and world]
    P --> H{Planning review}
    H --> S[Retrieve references and plan scene]
    S --> W[Write scene]
    W --> C[Critics and quality judge]
    C -->|Revision budget available| V[Revision plan]
    V --> W
    C -->|Accepted or cap reached| D[Persist scene and Story Bible updates]
    D -->|Next scene| S
    D -->|Chapter complete| J{Chapter review}
    J -->|Next chapter| S
    J -->|Last chapter| F[Final review and export]
```

The worker processes one durable job at a time. Review nodes use LangGraph interrupts and resume with the matching interrupt identity. Story Bible records and the manuscript stay scoped to the novel. MCP and provider responses are validated before they become agent inputs or structured scene output.

Critics execute sequentially to keep shared state and ordering predictable. The writer receives a bounded summary, relevant character and world details, research excerpts and the current scene plan. The graph still retains completed prose for compatibility with the original CLI and selective regeneration path.

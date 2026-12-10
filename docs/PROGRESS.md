# Progress

This document records the current implementation milestones and work that remains open. Tests are tied to the environment and date in the test report.

## Table of contents

1. [Milestones](#milestones)
2. [Remaining release work](#remaining-release-work)
3. [Related documents](#related-documents)

## Milestones

| Area | Status | Evidence |
| --- | --- | --- |
| Dependency locks, local startup, and CLI | Completed | Initial baseline, locked dependencies, and fresh CLI doctor checks recorded. |
| Agents, approvals, and restart recovery | Completed | The deterministic workflow and API acceptance cover multi-scene planning, bounded revision, and persisted review gates. |
| Story Bible, references, and MCP | Completed | Character and world edits, continuity recheck, reference index search, and MCP transport checks passed. Historical PostgreSQL tests cover SQL Story Bible storage. |
| Durable API, worker, and browser | Completed | Owner authorization, queue persistence, editor workflows, preferences, and browser continuity were exercised. |
| Exports and deterministic evaluation | Completed | Five export formats were validated. All six deterministic benchmark tasks passed in the documentation audit. |
| Local Ollama | Completed | Recorded live runs verified selected Qwen models for generation and continuity. |
| CI and container execution | In Progress | Workflows are defined and Compose configuration passed. A fresh container build and CI run are **To be confirmed**. |
| Hosted deployment, recovery drills, and hosted providers | In Progress | Production-oriented configuration and adapters are present. Live validation remains **To be confirmed**. |

## Remaining release work

1. Run the Compose startup check and backup restoration on a suitable host.
2. Validate hosted provider calls and live hybrid routing with authorized credentials and budgets.
3. Review the recorded ChromaDB advisories before shared deployment.
4. Expand coverage for invalid model output, repeated worker interruption, cancellation, and deployment authorization.
5. Validate long manuscripts and reduce growth from completed prose in checkpoints.
6. Extend chapter-level revision and improve how continuity identifies affected scenes.

## Related documents

- [Development plan](DEVELOPMENT_PLAN.md)
- [Test and deployment report](TEST_REPORT.md)
- [Deployment](DEPLOYMENT.md)

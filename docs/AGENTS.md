# Writing agents

| Stage | Implementation |
|---|---|
| Orchestration | `graph/workflow.py` owns routing, review interrupts and revision caps. The worker owns queue control and persistence. |
| Requirements | Requirement Analyzer turns a premise and optional structured inputs into a validated specification. |
| Architecture | Story Architect generates the premise, conflict, turning points and ordered chapter objectives. |
| People and setting | Character Agent builds protagonist and antagonist records. World Agent builds locations, factions, history and rules. |
| Research | Research Agent retrieves project documents through MCP and can incorporate explicitly configured external search queries. |
| Drafting | Scene Planner builds scene objectives and constraints. Writer generates prose and proposed scene facts. |
| Criticism | Continuity, character, style, plot and fact-checking nodes produce findings from scene prose and relevant context. |
| Evaluation and revision | Quality Judge scores the scene on a bounded scale. Revision Agent consolidates findings and routes back to Writer within configured caps. |
| Feedback | Feedback Analyzer identifies a revision scope. An explicitly selected scene constrains a request to that scene. |

Providers validate structured responses with the domain schemas in `models/novel.py`. Live adapters have request timeouts and bounded retry behavior. The offline demo supplies fixed structured fixtures and a controlled revision failure for testing.

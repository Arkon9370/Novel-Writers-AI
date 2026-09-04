# Novel-Writer-AI - Multi-Agent Novel Writer with MCP

**An agentic AI system that plans, researches, drafts, critiques, and revises full-length novels -> built with LangGraph, the Model Context Protocol (MCP), and Retrieval-Augmented Generation (RAG).**

**Status**: **Active Development**
- multi-agent workflow, MCP integration, persistent memory and evaluation framework implemented
- frontend and end-to-end refinement ongoing.

> This project started as two smaller experiments: a linear "Planner -> Researcher -> Writer -> Editor" book generator pipeline, and a standalone MCP-powered RAG assistant all evolved into something closer to a real writing platform: a graph of specialized agents that plan a story, build and maintain a persistent "Story Bible", write scene by scene, critique their own output from multiple angles, and revise only what actually needs revising.

---
## Why this project exists

I wanted to build something closer to how a real writing team actually works — a planner who owns the outline, a researcher who checks facts and keeps citations, a writer who drafts scenes with full context of what came before, and a set of critics who read the draft the way a continuity editor, a line editor, and a plot editor each would. Plus I also wanted the whole thing to be stateful and resumable, not a script that restarts from scratch every time something fails.

This project is my attempt to build a genuinely production-shaped agentic system using the kind of infrastructure (LangGraph, MCP, vector search, persistent state, checkpointing) that a real product in this space would need.

---

## What it actually does

Given a prompt (eg.-> "a dark psychological fantasy about a soldier whose memories were artificially created"), a structured spec (eg.-> genre, POV, tense, chapter count, themes...), and optionally adding some reference documents (like PDFs, DOCX, notes, prior drafts), the system will:

1. Turns the request into a structured `NovelSpecification`.
2. Designs a premise, act structure, and scene outline that fits the genre.
3. Builds out characters and world rules as structured, queryable data.
4. Researches supporting facts and creative reference material, from both uploaded documents (via a vector store) and the web, and keeps track of where they came from.
5. Breaks chapters into scene plans (who's in the scene, what has to happen, what continuity constraints apply).
6. Writes each scene with only the context it actually needs: not the entire novel crammed into one prompt.
7. Runs the draft past several specialized critics (like plot, fact-checking).
8. Scores the result against configurable quality thresholds and, if it falls short, revises only the affected scenes (not the whole book).
9. Updates the Story Bible with what changed (new facts, timeline events) so future scenes stay consistent.
10. Lets a human step in at any checkpoint (HITL) to approve, reject, edit, or give free-text feedback like ("make the villain more sympathetic") and routes that feedback to the right agents and the right scope automatically.
11. Exports the finished manuscript to Markdown, PDF, DOCX, or EPUB.

>Reference documents are treated strictly as inspiration, not source material to copy

---

## Architecture overview

```
                          USER
                           |
                           v
            intent +/ prompt +/ files +/ feedback
                           |
                           v
                  REQUIREMENT ANALYZER
                           |
                           v
                  ORCHESTRATOR  (LangGraph)
                           |
        +------------------+------------------+
        |                  |                  |
        v                  v                  v
STORY ARCHITECT     CHARACTER AGENT      WORLD AGENT
        |                  |                  |
        +------------------+------------------+
                           |
                           v
                    RESEARCH AGENT
                           |
                           v
                     MCP TOOL LAYER
                           |
        +------------------+------------------+
        |                  |                  |
        v                  v                  v
    WEB SEARCH        DOCUMENT RAG       STORY BIBLE
        |                  |                  |
        +------------------+------------------+
                           |
                           v
                     STORY BIBLE
                           |
                           v
                    SCENE PLANNER
                           |
                           v
                        WRITER
                           |
          +----------------+----------------+
          |                |                |
          v                v                v
   CONTINUITY CRITIC  CHARACTER CRITIC  PLOT CRITIC
          |                |                |
          +----------------+----------------+
                           |
                           v
                     FACT CHECKER
                           |
                           v
                    QUALITY JUDGE
                           |
                           v
                +----------+----------+
                |                     |
              FAIL                  PASS
                |                     |
                v                     v
         REVISION AGENT      STORY BIBLE UPDATE
                |                     |
                +--------------------+
                           |
                           v
                      NEXT CHAPTER
                           |
                           v
                   FINAL EVALUATION
                           |
                           v
                         EXPORT
```

In short:

```
USER → INTENT/FEEDBACK → ORCHESTRATOR → { AGENTS, MEMORY, TOOLS } → SHARED STATE
        → GENERATE → CRITIQUE → EVALUATE → (REVISE | CONTINUE) → HUMAN REVIEW → EXPORT
```
---

## Agent architecture

| Agent | Responsibility |
|---|---|
| **Orchestrator** | Owns the LangGraph state machine — decides which agent runs next, handles retries, routes human-approval checkpoints, triggers selective regeneration. |
| **Requirement Analyzer** | Converts a free-text prompt + optional structured config into a validated `NovelSpecification` (genre, tone, POV, tense, themes, chapter/word targets, constraints). |
| **Story Architect** | Builds the premise, theme, act structure, chapter outline, and chapter/scene objectives. Adapts structure to genre instead of forcing three acts on everything. |
| **Character Agent** | Creates and maintains structured character objects (goals, flaws, relationships, arc, current state/location/knowledge) and updates them as the story progresses. |
| **World Agent** | Builds and persists world rules — geography, factions, magic/technology systems, culture, history — whatever the genre actually needs. |
| **Research Agent** | Pulls supporting facts from user documents (via RAG) and the web, with full provenance (source, URL, page, confidence) and no invented citations. |
| **Scene Planner** | Breaks each chapter objective into a detailed scene spec: characters present, location, conflict, emotional arc, required beats, continuity constraints. |
| **Writer** | Drafts prose for one scene at a time from the scene plan + retrieved Story Bible context. Returns structured output (prose + new events + character/timeline updates), not just raw text. |
| **Continuity Critic** | Checks chronology, locations, injuries, ages, relationships, and object ownership against the Story Bible. |
| **Character Critic** | Checks motivation, personality consistency, dialogue voice, and arc progression. |
| **Style Critic** | Checks prose quality, repetition, pacing, tone, POV/tense consistency. |
| **Plot Critic** | Checks plot holes, stakes, pacing, and whether foreshadowing pays off. |
| **Fact Checker** | Verifies externally-checkable claims against research results — it looks things up, it doesn't guess. |
| **Quality Judge** | Scores the scene/chapter against configurable thresholds and decides pass/fail. |
| **Revision Agent** | Consolidates critic findings into a prioritized change list and regenerates only the affected scenes. |
| **Feedback Analyzer** | Classifies free-text human feedback (category, scope, priority) so it can be routed to the right agent instead of dumped straight into the Writer's prompt. |


---

## MCP architecture

[Model Context Protocol](https://modelcontextprotocol.io) is the interoperability layer agents use to reach external capabilities. Four logical MCP servers are exposed:
|Categories| Type |
|---|---|
| **Research MCP Server** | `search_web`, `search_news`, `search_articles`, `search_blogs`, `search_books` |
|**Knowledge MCP Server**|`search_reference_documents`, `retrieve_document`, `search_story_bible`, `search_previous_chapters`, `search_previous_scenes`|
|**Story MCP Server**|`get_character`, `update_character`, `get_location`, `get_timeline`, `get_plot_threads`, `get_world_rule`, `save_scene`, `update_story_bible`|
|**Utility MCP Server**|`word_count`, `validate_structure`, `calculate_reading_time`, `check_chapter_length`|

>Agents call these tools through an MCP client rather than hard-coding direct calls wherever possible which keeps the tool boundary explicit and makes it straightforward to add a new capability without touching agent internals.

---

## RAG & document ingestion

Ingestion pipeline in short:

```
Upload → file-type detection → text extraction → cleaning → chunking
       → metadata extraction → embedding → vector store
```

Metadata is preserved per chunk as `document_id`, `filename`, `page`, `section`, `chunk_id`, `source_type`, `created_at` so that retrieval results can be traced back to an exact page.

The vector store sits behind a small abstraction:

```python
class VectorStore:
    def add_documents(...): ...
    def similarity_search(...): ...
    def delete(...): ...
    def update(...): ...
```

ChromaDB is the default implementation (it's what the original RAG project already used), but nothing in the agent layer talks to ChromaDB directly, so swapping in Qdrant, Pinecone, or Weaviate later is a backend change possible in the future.

### Originality safeguards: inspiration vs. copying

If a user uploads an existing novel as inspiration, the system is explicitly designed not to reproduce it. Retrieval and research prompts separate *reference material* from *content to copy*: agents are instructed to extract themes, structure, pacing, and stylistic patterns — not lift sentences. An optional *originality checker* compares generated prose against retrieved reference chunks and flags unusually high overlap for review.

It's here to catch accidental over-reliance on source text and keep the process transparent, avoid copyright issues.

---

## The "Story Bible"

The Story Bible is the system's long-term memory of the novel itself which includes characters, locations, world rules, factions, timeline, plot threads all stored both as *structured records* (for exact lookups like "what is Arin's current injury status") and as *vector embeddings* (for semantic queries like "what do we know about the Blackspire garrison"). Here's an example:

```json
{
  "character": "Arin",
  "current_location": "Blackspire",
  "status": "injured",
  "known_facts": [
    "His brother was murdered",
    "Kael knows something about the murder"
  ],
  "relationships": {
    "Mira": "sister",
    "Kael": "former commander"
  }
}
```

The Writer agent queries the Story Bible before drafting a scene instead of relying on the model to remember the whole novel from context. After a scene is written, the Story Bible is updated with whatever changed like new facts, character state, timeline events, so the next scene starts from an accurate picture.

---

## Memory architecture


| Layer | Stores | Why it's used |
|---|---|---|
| **PostgreSQL** | Projects, novels, chapters, scenes, characters, revisions, feedback, agent runs, quality scores | Structured, relational, needs to survive restarts and support exact queries. |
| **Vector DB (ChromaDB)** | Document chunks, research results, chapter/scene summaries, character/world descriptions | Semantic retrieval like "find what's relevant," not "find by exact ID." |
| **Redis** | Active workflow state, job status, locks, streaming progress, short-lived caches | Fast, ephemeral, coordination between concurrent agent runs. |

Long documents (a full chapter, a full research dump) are never kept whole inside the LangGraph state object passed between nodes as the state carries *references and IDs*, and agents fetch the full content only when they really need it. This keeps state transitions easy, cheap and keeps individual agent context windows small and relevant.

---

## Human-in-the-loop workflow

The system pauses for human review at meaningful checkpoints like at requirements, premise, characters, world, outline, each chapter, and the final manuscript and then accepts: *approve, reject, edit, request changes, regenerate, continue* with the help of Feedback Analyzer rather than being piped straight to the Writer.

---

## Quality evaluation & revision loop

Every scene/chapter is scored across multiple dimensions, like:

```
Plot coherence:        0–10
Character consistency: 0–10
Continuity:             0–10
Pacing:                 0–10
Dialogue:               0–10
Style adherence:        0–10
Factuality:             0–10
Originality:            0–10
Overall:                0–10
```

And the thresholds are configurable per project, like:

```
quality_thresholds:
  overall: 8.0
  continuity: 8.5
  factuality: 8.0
```

Termination of the revision loop is a combination of quality threshold, a maximum revision cap, and human approval where it's requested.

---

## Getting started

### Prerequisites

- Python 3.11+
- [Ollama](https://ollama.com) (for local models) — or an OpenAI/Anthropic API key if using a hosted provider
- Docker + Docker Compose (for the full stack: Postgres, Redis, vector DB, MCP servers)
- Node.js 18+ (frontend only) (still working on this)

### Setup

```bash
git clone [repo link]
cd [repo folder]
cp .env.example .env
```
Fill in what you need:

```env
DATABASE_URL=postgresql://user:password@localhost:5432/novelwriter
REDIS_URL=redis://localhost:6379
OLLAMA_BASE_URL=http://localhost:11434
OPENAI_API_KEY=
ANTHROPIC_API_KEY=
VECTOR_DB_URL=./vector_store
```

```bash
pip install -r requirements.txt
pip install -e .                  # or, if using pyproject.toml:
ollama serve
ollama pull mistral      # or llama3, phi3, gemma2...
```
---

## Configuration

`config.yaml`:

```yaml
book:
  title: "Working Title"
  genre: "dark fantasy"
  pov: "third person limited"
  tense: "past"
  num_chapters: 20
  target_word_count: 80000

pipeline:
  max_edit_iterations: 3
  retry_attempts: 3

quality_thresholds:
  overall: 8.0
  continuity: 8.5
  factuality: 8.0

models:
  planning: "gpt-4.1"        # or a local Ollama model
  writing: "claude-sonnet"
  classification: "gpt-4.1-mini"
  embeddings: "text-embedding-3-large"
```

Model routing is cheap and enables fast models handle to classification and summarization, while stronger models are used for writing and criticism which keeps cost and latency less without sacrificing quality.

---

## Running locally

**Backend (FastAPI):**

```bash
uvicorn apps.api.main:app --reload --port 8000
```

**Frontend (Next.js):**

```bash
cd apps/frontend
npm install
npm run dev
```

Open `http://localhost:3000`.

**CLI (for quick testing without the frontend):**

```bash
python scripts/generate_novel.py --prompt "A soldier discovers his memories were manufactured." --chapters 10
```

---

## Running with Docker

```bash
docker compose up
```

This brings up the frontend, backend, PostgreSQL, Redis, the vector store, and each MCP server. Some components (e.g. a specific MCP server) can be disabled for lighter local development.

---

## Testing

```bash
pytest tests/unit            # loaders, chunking, retrieval, validators
pytest tests/agents          # structured-output validation, retry/fallback behavior
pytest tests/integration     # ingestion → RAG → research → writer → critics → judge
pytest tests/mcp             # each MCP tool tested independently
pytest tests/e2e             # full generation, revision, checkpoint-recovery flows
```
---

## Evaluation methodology

`evaluation/` tracks three kinds of metrics:

- **Agent metrics** — task success rate, tool-call success rate, routing accuracy, average latency.
- **Novel metrics** — plot coherence, character consistency, continuity, style adherence, factuality, originality, and (where available) human preference ratings.
- **System metrics** — end-to-end generation time, LLM/MCP call counts, token usage, cost, revision count, and checkpoint-recovery success rate.

---

## Known limitations

- A sufficiently long novel can still accumulate errors that critics miss.
- The originality checker is a similarity checker, not a copyright-clearance tool.
- Web research quality depends entirely on what the underlying search provider returns.
- Full novel generation will be a genuinely long-running job so checkpointing makes it resumable, but not instant.

---

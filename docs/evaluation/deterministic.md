# Workflow Check Report

Executed 2026-12-23T14:26:39.538936+00:00 in **demo** mode.
Dataset SHA-256 `383bab000e8dd45a5e00f6f2860e25b61f42d8f8fd2a43873e4650b22dba22f0`.
Model routes planning · MockProvider, writing · MockProvider, criticism · MockProvider, classification · MockProvider

**Tasks with every check passing:** 100% (6/6)
**Average latency:** 3.74s per task

> These checks show whether the workflow behaves correctly. They do not measure writing quality. Demo mode returns fixed text and scores, so this report leaves quality out. Run `python -m evaluation.quality` for accuracy against labelled answers.

## Results by task

| Task | Category | Success | Chapters | Latency (s) | Overall Quality | Notes |
|---|---|---|---|---|---|---|
| basic_fantasy | novel_generation | ✅ | 3 | 15.54 | - |  |
| basic_scifi | novel_generation | ✅ | 3 | 0.73 | - |  |
| with_reference_docs | reference_document | ✅ | 2 | 3.09 | - |  |
| revision_workflow | revision | ✅ | 3 | 0.97 | - |  |
| continuity_stress | continuity | ✅ | 5 | 1.14 | - |  |
| checkpoint_recovery | resilience | ✅ | 3 | 0.99 | - | checkpoint_recovered=True |

## Per-task detail

### basic_fantasy (novel_generation)
Simple novel generation, no reference documents
- Success: True
- Nodes executed: 42
- Model calls: 32
- Revision count: 0
- Tool call success rate: 100%
- Requested chapters written: passed
- Every scene judged: passed
- Protagonist and antagonist distinct: passed
- Story bible covers every scene: passed
- Workflow finished: passed

### basic_scifi (novel_generation)
Different genre, tests genre-adaptive story architecture
- Success: True
- Nodes executed: 42
- Model calls: 32
- Revision count: 0
- Tool call success rate: 100%
- Requested chapters written: passed
- Every scene judged: passed
- Protagonist and antagonist distinct: passed
- Story bible covers every scene: passed
- Workflow finished: passed

### with_reference_docs (reference_document)
Novel generation with an ingested worldbuilding reference document, checks the Research Agent retrieves and cites it
- Success: True
- Nodes executed: 31
- Model calls: 23
- Revision count: 0
- Tool call success rate: 100%
- Requested chapters written: passed
- Every scene judged: passed
- Protagonist and antagonist distinct: passed
- Story bible covers every scene: passed
- Reference passage cited: passed
- Retrieved through mcp: passed
- Workflow finished: passed

### revision_workflow (revision)
Generate then submit feedback targeting one chapter, checks selective regeneration and that untouched chapters are unchanged
- Success: True
- Nodes executed: 42
- Model calls: 42
- Revision count: 0
- Tool call success rate: 100%
- Requested chapters written: passed
- Every scene judged: passed
- Protagonist and antagonist distinct: passed
- Story bible covers every scene: passed
- Feedback targets named chapter: passed
- Targeted scenes rewritten: passed
- Other scenes unchanged: passed
- Workflow finished: passed

### continuity_stress (continuity)
Longer chapter count to stress-test character-state persistence across many chapters
- Success: True
- Nodes executed: 64
- Model calls: 50
- Revision count: 0
- Tool call success rate: 100%
- Requested chapters written: passed
- Every scene judged: passed
- Protagonist and antagonist distinct: passed
- Story bible covers every scene: passed
- Workflow finished: passed

### checkpoint_recovery (resilience)
Simulates a crash mid-generation and measures whether resume completes without restarting from scratch
- Success: True
- Nodes executed: 42
- Model calls: 33
- Revision count: 0
- Tool call success rate: 100%
- Saved work existed at crash: passed
- Saved scenes unchanged: passed
- Planning not repeated: passed
- Requested chapters written: passed
- Every scene judged: passed
- Protagonist and antagonist distinct: passed
- Story bible covers every scene: passed
- Workflow finished: passed
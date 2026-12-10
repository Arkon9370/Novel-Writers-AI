# Evaluation benchmark report

This report records the benchmark run and the resulting task measurements.

## Table of contents

1. [Run summary](#run-summary)
2. [Results by task](#results-by-task)
3. [Per-task detail](#per-task-detail)
4. [Related documents](#related-documents)

## Run summary

Executed 2026-12-04T12:43:45.278162+00:00 in **demo** mode.
Dataset SHA-256 `ebe19cb22f859c5c8f538de2d5a1445471c852a29ab17bff8e21b281166556f4`.
**Model routes**

| Role | Provider |
| --- | --- |
| Planning | MockProvider |
| Writing | MockProvider |
| Criticism | MockProvider |
| Classification | MockProvider |

**Task success rate:** 100% (6/6)
**Average latency:** 1.31s per task
**Average overall quality score:** 8.40/10

The configured Quality Judge generated these scores. With MockProvider, they measure scoring and reporting behavior in the deterministic fixture. Live writing quality requires a separate provider evaluation.

## Results by task

| Task | Category | Success | Chapters | Latency (s) | Overall quality | Notes |
|---|---|---|---|---|---|---|
| basic_fantasy | novel_generation | Passed | 3 | 1.47 | 8.40 |  |
| basic_scifi | novel_generation | Passed | 3 | 0.79 | 8.40 |  |
| with_reference_docs | reference_document | Passed | 2 | 2.60 | 8.40 |  |
| revision_workflow | revision | Passed | 3 | 0.82 | 8.40 |  |
| continuity_stress | continuity | Passed | 5 | 1.45 | 8.40 |  |
| checkpoint_recovery | resilience | Passed | 3 | 0.70 | 8.40 | checkpoint_recovered=True |

## Per-task detail

### basic_fantasy (novel_generation)
Simple novel generation, no reference documents
- Success: True
- Nodes executed: 42
- Model calls: 29
- Revision count: 0
- Quality: plot=8.5 character=8.7 continuity=9.0 pacing=8.2 dialogue=7.9 style=8.4 factuality=9.0 originality=8.0

### basic_scifi (novel_generation)
Different genre, tests genre-adaptive story architecture
- Success: True
- Nodes executed: 42
- Model calls: 29
- Revision count: 0
- Quality: plot=8.5 character=8.7 continuity=9.0 pacing=8.2 dialogue=7.9 style=8.4 factuality=9.0 originality=8.0

### with_reference_docs (reference_document)
Novel generation with an ingested worldbuilding reference document, checks the Research Agent retrieves and cites it
- Success: True
- Nodes executed: 31
- Model calls: 21
- Revision count: 0
- Tool calls succeeded: 2 of 2
- Quality: plot=8.5 character=8.7 continuity=9.0 pacing=8.2 dialogue=7.9 style=8.4 factuality=9.0 originality=8.0

### revision_workflow (revision)
Generate then submit feedback targeting one chapter, checks selective regeneration and that untouched chapters are unchanged
- Success: True
- Nodes executed: 42
- Model calls: 38
- Revision count: 0
- Quality: plot=8.5 character=8.7 continuity=9.0 pacing=8.2 dialogue=7.9 style=8.4 factuality=9.0 originality=8.0

### continuity_stress (continuity)
Longer chapter count to stress-test character-state persistence across many chapters
- Success: True
- Nodes executed: 64
- Model calls: 45
- Revision count: 0
- Quality: plot=8.5 character=8.7 continuity=9.0 pacing=8.2 dialogue=7.9 style=8.4 factuality=9.0 originality=8.0

### checkpoint_recovery (resilience)
Simulates a crash mid-generation and measures whether resume completes without restarting from scratch
- Success: True
- Nodes executed: 42
- Model calls: 29
- Revision count: 0
- Quality: plot=8.5 character=8.7 continuity=9.0 pacing=8.2 dialogue=7.9 style=8.4 factuality=9.0 originality=8.0

## Related documents

- [Matching JSON results](deterministic.json)
- [Testing](../TESTING.md)
- [Test and deployment report](../TEST_REPORT.md)

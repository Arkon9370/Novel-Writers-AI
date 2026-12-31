# Accuracy results

Measured on December 23, 2026 with hand-labelled cases in `evaluation/datasets/`. Settings were chosen on the `tune` cases. The tables show the `held-out` cases. The sets are small, so read the numbers as an indication, not a benchmark.

## Contradiction detection

`qwen2.5:3b` through local Ollama. Each scene contradicts a character's background by name, contradicts it by pronoun, or agrees with it. The previous version is commit `d4d3a65` on the same cases.

| Held-out cases | Previous version | Current version |
| --- | --- | --- |
| Contradictions found, character named | 5 of 12 | 12 of 12 |
| Contradictions found, pronoun only | 0 of 12 | 11 of 12 |
| Consistent scenes left alone | 11 of 12 | 10 of 12 |

The remaining weak point is false alarms. Two of 12 consistent scenes were flagged. A flagged scene waits for the author, who sees both quoted passages and can accept the draft. On the `tune` cases the current version found 16 of 21 contradictions and left 7 of 11 consistent scenes alone, so results vary with the kind of fact. [All cases](continuity.json)

## Reference search

One reference document is split by the real chunker, then searched with 20 held-out questions. A question counts when the passage that answers it is in the first five results, which is what the writer receives.

| Held-out questions | Previous default (words, 800-character chunks) | Words, 400 | Meaning, 400 | Hybrid, 400 (default) |
| --- | --- | --- | --- | --- |
| Reworded, few shared words | 3 of 14 | 5 of 14 | 11 of 14 | 11 of 14 |
| Shared words | 4 of 6 | 6 of 6 | 5 of 6 | 6 of 6 |

The document changes topic every two sentences, which is harder than most reference material. Smaller chunks help because the research step passes on at most 400 characters of each passage. Documents indexed before this change keep their old chunks until you choose **Reindex**. [All questions](retrieval.json)

## Reproduce

```bash
make evaluate
NOVEL_LLM_MODE=local OLLAMA_MODEL=qwen2.5:3b make evaluate-continuity
```

The [workflow checks](deterministic.md) cover pipeline behaviour with the demo provider. They do not measure quality.

"""
evaluation/quality.py
------------------------
Measures two parts of the system against hand-labelled answers:

  python -m evaluation.quality retrieval    word, meaning and hybrid search on the same questions
  python -m evaluation.quality continuity   the contradiction check, using the configured model

Settings are chosen on the `tune` cases. Quote the `held-out` numbers.
The workflow benchmark in evaluation/run.py checks that the pipeline runs. It
does not measure quality.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
from datetime import datetime, timezone
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import time

from evaluation.report import RESULTS_DIR

DATASETS = Path(__file__).parent / "datasets"


def evaluate_retrieval() -> dict:
    from config.settings import CONFIG
    from ingestion.chunker import chunk_text
    from ingestion.embeddings import get_embedding_function
    from memory.vector_store import ChromaVectorStore, HybridVectorStore

    data = json.loads((DATASETS / "retrieval.json").read_text(encoding="utf-8"))
    settings = CONFIG["vector_store"]
    passages = {passage["id"]: passage["text"] for passage in data["passages"]}
    # Index one document through the real chunker, because chunk boundaries affect what a search can find.
    texts = chunk_text("\n\n".join(passages.values()), CONFIG["ingestion"]["chunk_size"], CONFIG["ingestion"]["overlap"])
    ids = [f"chunk-{index}" for index in range(len(texts))]
    rows = []
    with TemporaryDirectory() as directory:
        model = get_embedding_function({"kind": "minilm"})
        words = ChromaVectorStore(directory, "words", get_embedding_function({"kind": "hashing"}),
                                  settings["relevance_threshold"])
        meaning = ChromaVectorStore(directory, "meaning", model, settings["semantic_threshold"])
        hybrid = HybridVectorStore(words, meaning, model, Path(directory) / ".lock")
        try:
            hybrid.add_documents(texts, [{"source": "guide"}] * len(ids), ids)
            if not hybrid.finish_indexing(timeout=300):
                raise RuntimeError("The MiniLM search model is unavailable.")
            for question in data["questions"]:
                answer = passages[question["answer"]].split(". ")[0][-45:]
                for name, store in (("words", words), ("meaning", meaning), ("hybrid", hybrid)):
                    found = [answer in hit.text for hit in store.similarity_search(question["question"], k=5)]
                    rows.append({**question, "search": name, "top1": any(found[:1]), "top5": any(found)})
        finally:
            hybrid.close()
    summary = defaultdict(lambda: {"questions": 0, "top1": 0, "top5": 0})
    for row in rows:
        entry = summary[f"{row['split']} · {row['kind']} · {row['search']}"]
        entry["questions"] += 1
        entry["top1"] += row["top1"]
        entry["top5"] += row["top5"]
    return {"summary": dict(summary), "rows": rows}


def evaluate_continuity(find=None) -> dict:
    from llm.router import execution_mode, get_provider
    from agents.continuity_review import find_conflict

    if execution_mode() == "demo":
        raise SystemExit("Set NOVEL_LLM_MODE to a real model. The demo provider cannot judge a contradiction.")
    find, provider = find or find_conflict, get_provider("criticism")
    rows = []
    for case in json.loads((DATASETS / "continuity.json").read_text(encoding="utf-8")):
        memory = {"characters": case["characters"], "world_rules": {}, "timeline": [], "plot_threads": []}
        finding = find(case["scene"], memory, provider)
        line = case["contradiction"]
        rows.append({"id": case["id"], "split": case["split"], "kind": case["kind"], "flagged": finding is not None,
                     "correct": bool(finding and line in (finding.evidence or "")) if line else finding is None,
                     "evidence": finding.evidence if finding else None})
    summary = defaultdict(lambda: {"cases": 0, "correct": 0})
    for row in rows:
        entry = summary[f"{row['split']} · {row['kind']}"]
        entry["cases"] += 1
        entry["correct"] += row["correct"]
    return {"model": getattr(provider, "model", type(provider).__name__), "summary": dict(summary), "rows": rows}


def main() -> None:
    parser = argparse.ArgumentParser(description="Measure retrieval or continuity against labelled answers.")
    parser.add_argument("subject", choices=("retrieval", "continuity"))
    subject = parser.parse_args().subject
    started = time.monotonic()
    result = evaluate_retrieval() if subject == "retrieval" else evaluate_continuity()
    result = {"subject": subject, "executed_at": datetime.now(timezone.utc).isoformat(),
              "seconds": round(time.monotonic() - started, 1), **result}
    for group, counts in result["summary"].items():
        print(f"{group:42s} " + "  ".join(f"{key} {value}" for key, value in counts.items()))
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    path = RESULTS_DIR / f"{subject}_{time.strftime('%Y%m%d_%H%M%S')}.json"
    path.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"{result['seconds']}s · {path}")


if __name__ == "__main__":
    main()

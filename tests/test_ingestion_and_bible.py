"""
tests/test_ingestion_and_bible.py
------------------------------------
Milestone-2 tests: ingestion pipeline, VectorStore, Story Bible.
All offline (HashingEmbeddingFunction, no model-hub network needed).
"""
import shutil
import tempfile
from pathlib import Path

import pytest

from ingestion.chunker import chunk_text
from ingestion.embeddings import HashingEmbeddingFunction
from ingestion.pipeline import ingest_file
from memory.vector_store import ChromaVectorStore
from memory.story_bible import StoryBible
from models.novel import Character


@pytest.fixture
def tmp_dir():
    d = tempfile.mkdtemp()
    yield d
    shutil.rmtree(d, ignore_errors=True)


def test_chunker_respects_size():
    text = "Sentence one. " * 200
    chunks = chunk_text(text, chunk_size=200, overlap=20)
    assert len(chunks) > 1
    assert all(len(c) <= 260 for c in chunks)  # allows boundary slack


def test_hashing_embedding_is_deterministic_and_normalized():
    ef = HashingEmbeddingFunction(dims=64)
    v1 = ef(["hello world"])[0]
    v2 = ef(["hello world"])[0]
    assert v1 == v2
    norm = sum(x * x for x in v1) ** 0.5
    assert abs(norm - 1.0) < 1e-6


def test_vector_store_add_and_search(tmp_dir):
    store = ChromaVectorStore(
        persist_directory=tmp_dir, collection_name="test",
        embedding_function=HashingEmbeddingFunction(dims=64), relevance_threshold=0.0,
    )
    store.add_documents(
        ["The dragon guarded the ancient library.", "Quarterly revenue grew 12 percent."],
        [{"topic": "fantasy"}, {"topic": "finance"}],
        ["a", "b"],
    )
    assert store.count() == 2
    results = store.similarity_search("dragon library", k=1)
    assert results[0].id == "a"


def test_story_bible_structured_roundtrip(tmp_dir):
    bible = StoryBible(novel_id="n1", storage_dir=tmp_dir, vector_store=None)
    char = Character(id="a1", name="Mira", role="supporting")
    bible.upsert_character(char)
    assert bible.get_character("Mira").role == "supporting"

    bible.add_plot_thread("Who is the traitor?")
    assert "Who is the traitor?" in bible.get_open_plot_threads()
    bible.resolve_plot_thread("Who is the traitor?")
    assert bible.get_open_plot_threads() == []

    # reload from disk to confirm persistence, not just in-memory state
    bible2 = StoryBible(novel_id="n1", storage_dir=tmp_dir, vector_store=None)
    assert bible2.get_character("Mira") is not None


def test_ingest_file_preserves_provenance(tmp_dir):
    src = Path(tmp_dir) / "notes.txt"
    src.write_text("The Spire archives were sealed after the Second Concord.")

    vector_dir = Path(tmp_dir) / "vectors"
    store = ChromaVectorStore(
        persist_directory=str(vector_dir), collection_name="refs",
        embedding_function=HashingEmbeddingFunction(dims=64), relevance_threshold=0.0,
    )
    bible = StoryBible(novel_id="n2", storage_dir=tmp_dir, vector_store=store)

    result = ingest_file(src, bible, source_label="notes.txt")
    assert result["status"] == "success"
    assert result["chunks_added"] == 1

    hits = bible.retrieve_relevant("Spire archives sealed", k=1, kind="reference_document")
    assert len(hits) == 1
    assert hits[0].metadata["source"] == "notes.txt"


def test_ingest_missing_file_reports_error(tmp_dir):
    bible = StoryBible(novel_id="n3", storage_dir=tmp_dir, vector_store=None)
    result = ingest_file(Path(tmp_dir) / "nope.txt", bible)
    assert result["status"] == "error"


def test_identical_content_ingested_for_two_novels_does_not_collide(tmp_dir):
    """
    Regression test: chunk IDs were originally derived from content hash
    alone, so ingesting byte-identical reference text for two different
    novels silently deduped against the same ID and the second novel's
    ingestion was a no-op. Chunk IDs must be scoped by novel_id.
    """
    src = Path(tmp_dir) / "notes.txt"
    src.write_text("The Hollow Wars ended when the last Spire fell to the resistance.")

    vector_dir = Path(tmp_dir) / "vectors"
    store = ChromaVectorStore(
        persist_directory=str(vector_dir), collection_name="refs",
        embedding_function=HashingEmbeddingFunction(dims=64), relevance_threshold=0.0,
    )
    bible_a = StoryBible(novel_id="novel-a", storage_dir=tmp_dir, vector_store=store)
    bible_b = StoryBible(novel_id="novel-b", storage_dir=tmp_dir, vector_store=store)

    result_a = ingest_file(src, bible_a, source_label="notes.txt")
    result_b = ingest_file(src, bible_b, source_label="notes.txt")

    assert result_a["chunks_added"] == 1
    assert result_b["chunks_added"] == 1, "second novel's ingestion must not be silently deduped by content hash alone"
    assert result_a["document_id"] != result_b["document_id"]
    assert store.count() == 2

    hits_a = bible_a.retrieve_relevant("Hollow Wars Spire resistance", k=5, kind="reference_document")
    hits_b = bible_b.retrieve_relevant("Hollow Wars Spire resistance", k=5, kind="reference_document")
    assert len(hits_a) == 1 and hits_a[0].metadata["novel_id"] == "novel-a"
    assert len(hits_b) == 1 and hits_b[0].metadata["novel_id"] == "novel-b"


def test_retrieve_relevant_scopes_to_novel_id_even_with_shared_collection(tmp_dir):
    """
    Regression test: retrieve_relevant originally filtered only by `kind`,
    not `novel_id`, so once a shared Chroma collection accumulated enough
    volume from other novels, a query could surface another novel's chunks
    instead of (or ranked above) the querying novel's own content.
    """
    vector_dir = Path(tmp_dir) / "vectors"
    store = ChromaVectorStore(
        persist_directory=str(vector_dir), collection_name="refs",
        embedding_function=HashingEmbeddingFunction(dims=64), relevance_threshold=0.0,
    )
    bible_a = StoryBible(novel_id="novel-a", storage_dir=tmp_dir, vector_store=store)
    bible_b = StoryBible(novel_id="novel-b", storage_dir=tmp_dir, vector_store=store)

    # same kind of content, different novels
    bible_a.index_reference_chunk("doc1", 0, "The dragon guarded the mountain pass.")
    bible_b.index_reference_chunk("doc2", 0, "The dragon guarded the mountain pass.")

    hits_a = bible_a.retrieve_relevant("dragon mountain pass", k=5, kind="reference_document")
    assert all(h.metadata["novel_id"] == "novel-a" for h in hits_a)

    hits_b = bible_b.retrieve_relevant("dragon mountain pass", k=5, kind="reference_document")
    assert all(h.metadata["novel_id"] == "novel-b" for h in hits_b)

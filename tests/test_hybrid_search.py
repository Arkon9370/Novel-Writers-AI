"""Hybrid reference search with a stand-in for the downloaded model."""
from memory.vector_store import ChromaVectorStore, HybridVectorStore
from ingestion.embeddings import HashingEmbeddingFunction

TOPICS = [{"money", "coins", "salt"}, {"burning", "fire", "bell"}, {"boats", "ships", "harbour"}]


class Topics:
    """Two texts are close when they mention the same topic, whatever words they use."""
    ready = True

    def prepare(self):
        if not self.ready:
            raise OSError("no network")

    def __call__(self, input):
        rows = []
        for text in input:
            words = set(text.lower().replace(".", "").replace("?", "").split())
            rows.append([float(bool(words & topic)) for topic in TOPICS] + [0.05])
        return rows

    embed_query = __call__

    @staticmethod
    def name():
        return "topics"

    def get_config(self):
        return {}

    def is_legacy(self):
        return False

    def supported_spaces(self):
        return ["cosine"]

    def default_space(self):
        return "cosine"

    @staticmethod
    def build_from_config(_):
        return Topics()


def open_store(path, model):
    words = ChromaVectorStore(str(path), "words", HashingEmbeddingFunction(), 0.15)
    return HybridVectorStore(words, ChromaVectorStore(str(path), "meaning", model, 0.5), model, path / ".lock")


TEXTS = ["Merchants settle debts in salt.", "The bell rings three times.", "Ships wait in the harbour."]


def add(store, novel="a"):
    store.add_documents(TEXTS, [{"novel_id": novel}] * 3, [f"{novel}{index}" for index in range(3)])


def test_reworded_question_finds_the_passage(tmp_path):
    store = open_store(tmp_path, Topics())
    try:
        add(store)
        assert store.finish_indexing(20)
        assert store.similarity_search("What burning warning exists?", k=1)[0].text == TEXTS[1]
        assert store.similarity_search("What burning warning exists?", k=1, where={"novel_id": "b"}) == []
    finally:
        store.close()


def test_rewritten_and_deleted_passages_leave_both_indexes(tmp_path):
    store = open_store(tmp_path, Topics())
    try:
        add(store)
        assert store.finish_indexing(20)
        store.upsert(["Boats crowd the quay."], [{"novel_id": "a"}], ["a1"])
        assert store.finish_indexing(20)
        assert "a1" not in [hit.id for hit in store.similarity_search("burning", k=3)]
        assert store.similarity_search("ships", k=3)[0].text in {"Boats crowd the quay.", TEXTS[2]}
        store.delete_matching({"novel_id": "a"})
        assert store.count() == 0 and store._meaning.count() == 0
    finally:
        store.close()


def test_existing_word_index_is_upgraded_when_opened(tmp_path):
    words = ChromaVectorStore(str(tmp_path), "words", HashingEmbeddingFunction(), 0.15)
    add(words)
    store = open_store(tmp_path, Topics())
    try:
        assert store.finish_indexing(20)
        assert store.similarity_search("coins", k=1)[0].text == TEXTS[0]
    finally:
        store.close()


def test_word_search_continues_without_the_model(tmp_path):
    model = Topics()
    model.ready = False
    store = open_store(tmp_path, model)
    try:
        add(store)
        assert not store.finish_indexing(20)
        assert store.similarity_search("salt debts", k=1)[0].text == TEXTS[0]
    finally:
        store.close()

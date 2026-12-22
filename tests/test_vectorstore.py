import pytest

from app.embeddings.embedder import Embedder, document_prompt, query_prompt
from app.models import Chunk
from app.vectorstore import pipeline
from app.vectorstore.store import VectorStore

VOCAB = ["tax", "revenue", "media", "campaign", "hr", "training"]


class FakeEmbedder:
    """Word-count vectors over a tiny vocabulary: similar words -> similar vectors. No network."""
    model, dim = "fake", len(VOCAB)

    def __init__(self):
        self.calls = 0

    def embed_documents(self, texts):
        self.calls += len(texts)
        return [self._vec(t) for t in texts]

    def embed_query(self, question):
        return self._vec(question)

    def _vec(self, text):
        words = text.lower().split()
        vec = [float(words.count(w)) for w in VOCAB]
        return vec if any(vec) else [0.01] * len(VOCAB)


def chunk(i: int, text: str) -> Chunk:
    return Chunk(id=f"pages-1#{i}", doc_id="pages-1", title="Services", url="https://x/s",
                 section=f"S{i}", text=text, modified="")


@pytest.fixture
def store(tmp_path):
    return VectorStore(path=tmp_path, collection="test_chunks")


def run(monkeypatch, chunks, embedder, store):
    monkeypatch.setattr(pipeline, "load_chunks", lambda: chunks)
    return pipeline.run_indexing(embedder=embedder, store=store)


def test_prompt_formats():
    assert document_prompt("Services — HR", "text") == "title: Services — HR | text: text"
    assert document_prompt("", "text") == "title: none | text: text"
    assert query_prompt("hi") == "task: search result | query: hi"


def test_missing_api_key_fails_fast():
    with pytest.raises(ValueError, match="GEMINI_API_KEY"):
        Embedder(api_key="")


def test_index_then_search_returns_most_similar_first(monkeypatch, store):
    chunks = [chunk(0, "tax revenue systems"), chunk(1, "media campaign work"), chunk(2, "hr training")]
    run(monkeypatch, chunks, FakeEmbedder(), store)
    hits = pipeline.search("media campaign", k=2, embedder=FakeEmbedder(), store=store)
    assert [h.id for h in hits][0] == "pages-1#1"
    assert hits[0].score > hits[1].score
    assert hits[0].url == "https://x/s" and hits[0].section == "S1"


def test_reindex_only_embeds_changed_and_deletes_removed(monkeypatch, store):
    run(monkeypatch, [chunk(0, "tax"), chunk(1, "media")], FakeEmbedder(), store)

    embedder = FakeEmbedder()
    stats = run(monkeypatch, [chunk(0, "tax"), chunk(2, "hr")], embedder, store)
    assert embedder.calls == 1                        # only the new chunk #2
    assert stats == {"embedded": 1, "removed": 1, "total": 2}
    assert set(store.hashes()) == {"pages-1#0", "pages-1#2"}


def test_changing_model_forces_reembedding():
    assert pipeline.content_hash("p", "model-a", 768) != pipeline.content_hash("p", "model-b", 768)

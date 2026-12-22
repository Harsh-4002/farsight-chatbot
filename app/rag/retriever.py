"""RETRIEVE: question -> relevant chunks (vector search + relevance cut-off)."""
import re

from app.config import settings
from app.embeddings.embedder import Embedder
from app.models import RetrievedChunk
from app.vectorstore.pipeline import search
from app.vectorstore.store import VectorStore

# Every page is about Farsight, so the name matches everything: it inflates all scores
# (~0.85) and drowns the words that matter ("services"). Search without it.
BRAND = re.compile(r"\bfarsight(\s+africa)?(\s+group)?\b", re.I)


def search_query(question: str) -> str:
    """ "What services does Farsight Africa offer?" -> "What services does the company offer?" """
    return BRAND.sub("the company", question)


class Retriever:
    def __init__(
        self,
        embedder: Embedder | None = None,
        store: VectorStore | None = None,
        k: int = settings.top_k,
        min_similarity: float = settings.min_similarity,
    ):
        self.embedder = embedder or Embedder()
        self.store = store or VectorStore()
        self.k = k
        self.min_similarity = min_similarity

    def retrieve(self, question: str) -> list[RetrievedChunk]:
        hits = search(search_query(question), self.k, embedder=self.embedder, store=self.store)
        return [h for h in hits if h.score >= self.min_similarity]  # off-topic scores ~0.50

"""ORCHESTRATE: chunks.json -> embed new/changed -> upsert -> delete removed. Plus search()."""
import hashlib
import json

from app.config import settings
from app.embeddings.embedder import Embedder, document_prompt
from app.logger import get_logger
from app.models import Chunk, RetrievedChunk
from app.vectorstore.store import VectorStore

log = get_logger(__name__)


def load_chunks() -> list[Chunk]:
    path = settings.processed_dir / "chunks.json"
    return [Chunk.model_validate(c) for c in json.loads(path.read_text(encoding="utf-8"))]


def content_hash(prompt: str, model: str, dim: int) -> str:
    """Changes when the embedded text OR the model/size changes -> triggers re-embedding."""
    return hashlib.sha256(f"{model}|{dim}|{prompt}".encode()).hexdigest()


def run_indexing(embedder: Embedder | None = None, store: VectorStore | None = None) -> dict[str, int]:
    embedder = embedder or Embedder()
    store = store or VectorStore()
    chunks = load_chunks()

    prompts = [document_prompt(c.heading, c.text) for c in chunks]
    hashes = [content_hash(p, embedder.model, embedder.dim) for p in prompts]
    stored = store.hashes()

    todo = [i for i, c in enumerate(chunks) if stored.get(c.id) != hashes[i]]
    removed = sorted(set(stored) - {c.id for c in chunks})
    log.info("%d chunks: %d new/changed, %d unchanged, %d removed",
             len(chunks), len(todo), len(chunks) - len(todo), len(removed))

    vectors = embedder.embed_documents([prompts[i] for i in todo])
    store.upsert([chunks[i] for i in todo], vectors, [hashes[i] for i in todo])
    store.delete(removed)

    log.info("Index now holds %d chunks -> %s", store.count(), settings.chroma_dir)
    return {"embedded": len(todo), "removed": len(removed), "total": store.count()}


def search(
    question: str,
    k: int = 5,
    embedder: Embedder | None = None,
    store: VectorStore | None = None,
) -> list[RetrievedChunk]:
    embedder = embedder or Embedder()
    store = store or VectorStore()
    return store.query(embedder.embed_query(question), k)

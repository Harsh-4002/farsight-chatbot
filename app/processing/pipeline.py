"""ORCHESTRATE: documents.json -> chunk -> dedupe -> chunks.json -> report."""
import json

from app.config import settings
from app.logger import get_logger
from app.models import Chunk, Document
from app.processing.chunker import chunk_document, dedupe_chunks

log = get_logger(__name__)


def load_documents() -> list[Document]:
    path = settings.processed_dir / "documents.json"
    return [Document.model_validate(d) for d in json.loads(path.read_text(encoding="utf-8"))]


def run_chunking() -> list[Chunk]:
    docs = load_documents()
    chunks = [c for doc in docs for c in chunk_document(doc)]
    unique = dedupe_chunks(chunks)
    if len(unique) < len(chunks):
        log.info("dropped %d duplicate chunks", len(chunks) - len(unique))

    path = settings.processed_dir / "chunks.json"
    path.write_text(
        json.dumps([c.model_dump() for c in unique], ensure_ascii=False, indent=2), encoding="utf-8"
    )
    log.info("Saved %d chunks from %d documents -> %s", len(unique), len(docs), path)
    _report(docs, unique)
    return unique


def _report(docs: list[Document], chunks: list[Chunk]) -> None:
    words = [c.word_count for c in chunks]
    print(f"\nchunks: {len(chunks)} | words min/avg/max: "
          f"{min(words)}/{sum(words) // len(words)}/{max(words)}")
    print("\nCHUNKS | TITLE")
    print("-" * 60)
    for doc in docs:
        count = sum(c.doc_id == doc.id for c in chunks)
        print(f"{count:>6} | {doc.title[:50]}")

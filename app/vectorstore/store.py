"""STORE: chunk vectors + metadata in ChromaDB; nearest-neighbour search. Only module using Chroma."""
from pathlib import Path

import chromadb

from app.config import settings
from app.models import Chunk, RetrievedChunk


class VectorStore:
    def __init__(
        self,
        path: Path = settings.chroma_dir,
        collection: str = settings.chroma_collection,
    ):
        self.client = chromadb.PersistentClient(path=str(path))  # a local folder, no server
        self.collection = self.client.get_or_create_collection(
            collection,
            configuration={"hnsw": {"space": "cosine"}},
            embedding_function=None,                            # we supply Gemini vectors
        )

    def count(self) -> int:
        return self.collection.count()

    def hashes(self) -> dict[str, str]:
        """{chunk id: content_hash} of everything stored — used to skip unchanged chunks."""
        stored = self.collection.get(include=["metadatas"])
        return {i: m.get("content_hash", "") for i, m in zip(stored["ids"], stored["metadatas"])}

    def upsert(self, chunks: list[Chunk], vectors: list[list[float]], hashes: list[str]) -> None:
        if not chunks:
            return
        self.collection.upsert(                                 # insert or replace by id
            ids=[c.id for c in chunks],
            embeddings=vectors,
            documents=[c.text for c in chunks],
            metadatas=[
                {"doc_id": c.doc_id, "title": c.title, "url": c.url, "section": c.section,
                 "modified": c.modified, "content_hash": h}
                for c, h in zip(chunks, hashes)
            ],
        )

    def delete(self, ids: list[str]) -> None:
        if ids:
            self.collection.delete(ids=ids)

    def query(self, vector: list[float], k: int = 5) -> list[RetrievedChunk]:
        """k most similar chunks, best first."""
        res = self.collection.query(
            query_embeddings=[vector],
            n_results=min(k, max(self.count(), 1)),
            include=["documents", "metadatas", "distances"],
        )
        return [
            RetrievedChunk(
                id=cid, text=doc, score=1 - dist,               # cosine distance -> similarity
                doc_id=meta["doc_id"], title=meta["title"], url=meta["url"],
                section=meta["section"], modified=meta["modified"],
            )
            for cid, doc, meta, dist in zip(
                res["ids"][0], res["documents"][0], res["metadatas"][0], res["distances"][0]
            )
        ]

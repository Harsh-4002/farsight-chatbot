# Feature 04 — Vector store (ChromaDB)

**Status:** Done · **Package:** `app/vectorstore/` · **CLIs:** `python -m scripts.index`, `python -m scripts.search "question"`

## Purpose
Persist chunk vectors + metadata and answer "which chunks are closest in meaning to this question?"

## Design
- `store.py` — `VectorStore`: `chromadb.PersistentClient(path=data/chroma/)` (local folder,
  gitignored, no server). Collection `farsight_chunks`, `configuration={"hnsw": {"space": "cosine"}}`,
  `embedding_function=None` (we always pass Gemini vectors; Chroma's own model is never used).
- Stored per chunk: id = `Chunk.id`, document = `chunk.text`, metadata =
  `{doc_id, title, url, section, modified, content_hash}`.
- `query(vector, k)` → `list[RetrievedChunk]` (Chunk + `score` = 1 − cosine distance), best first.

## Indexing (`pipeline.run_indexing`)
load `chunks.json` → build `document_prompt`s → `content_hash = sha256(model|dim|prompt)` →
embed only chunks whose hash differs from the stored one → `upsert` → `delete` ids no longer in
`chunks.json` → log counts. Idempotent: a second run embeds 0.

## Search (`pipeline.search(question, k=5)`)
`Embedder.embed_query` → `VectorStore.query`. Phase 5's retriever builds on this.

## Retrieval check (2026-09-24, 56 chunks)
| Question | Top hit | Score |
|---|---|---|
| Who is the CEO? | Leadership — Abdirisak M Aden, Founder & CEO | 0.72 |
| Do you help governments collect taxes? | Technology & Innovation — LRA ITAS | 0.73 |
| How can I contact you in Nairobi? | Contact Us - Offices & Careers | 0.73 |
| Can I apply for a job? | Contact — Working at Farsight | 0.72 |
| Which countries do you work in? | Home — Countries of Practice (map transcription) | 0.74 |
| social media campaigns | Strategic Communication — Social Media Campaigns | 0.74 |
| What is the weather in Paris? (off-topic) | (anything) | ~0.50 |

Relevant hits score ~0.66–0.75, off-topic ~0.50 → start Phase 5's `min_similarity` around **0.60**.

## Tests (`tests/test_vectorstore.py`)
Temp-dir Chroma + `FakeEmbedder` (word-count vectors, no network): prompt formats, missing key,
search ordering + metadata, incremental re-index (only changed embedded, removed deleted),
model change forces re-embed.

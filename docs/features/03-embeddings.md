# Feature 03 — Embeddings (Gemini)

**Status:** Done · **Package:** `app/embeddings/` · used by `scripts.index` and `scripts.search`

## Purpose
Turn chunk text and user questions into vectors (lists of numbers capturing meaning) so
semantically similar text can be found, even with different wording ("tax collection" ↔ "revenue").

## Design (`embedder.py`)
- SDK: `google-genai` (`from google import genai`). Model **`gemini-embedding-2`**, 768 dims
  (`embedding_dim`; 128–3072 allowed, the model auto-normalizes truncated vectors).
  Verified against https://ai.google.dev/gemini-api/docs/embeddings on 2026-09-24.
- **No `task_type` on gemini-embedding-2** — the task goes *into the text*:
  - chunks: `document_prompt(title, text)` → `"title: {chunk.heading} | text: {chunk.text}"`
  - questions: `query_prompt(q)` → `"task: search result | query: {q}"`
- **Batching gotcha:** passing a plain list of strings returns ONE aggregated vector. Each text
  is wrapped in its own `types.Content`, and `_embed` raises if #vectors ≠ #texts.
- Batches of `embedding_batch_size` (16) — the request limit is 8,192 tokens total.
- Retries: `HttpRetryOptions(attempts=4, initial_delay=2.0)` on the client.
- `Embedder(api_key="")` raises `ValueError` immediately (clear message, key never logged).

## Interface
```python
Embedder().embed_documents(prompts: list[str]) -> list[list[float]]   # prompts from document_prompt()
Embedder().embed_query(question: str) -> list[float]                  # applies query_prompt()
```
Swap in any object with `model`, `dim`, `embed_documents`, `embed_query` for tests (see
`FakeEmbedder` in `tests/test_vectorstore.py`).

## Settings
`embedding_model="gemini-embedding-2"`, `embedding_dim=768`, `embedding_batch_size=16`, `gemini_api_key`.
Changing model or dim changes every `content_hash` → next `scripts.index` re-embeds everything
(vectors from different models are not comparable).

## Cost
56 chunks ≈ 5k tokens per full re-index — negligible; unchanged chunks are never re-embedded.

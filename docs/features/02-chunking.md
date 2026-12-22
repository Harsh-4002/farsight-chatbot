# Feature 02 — Chunking

**Status:** Done · **Package:** `app/processing/` · **CLI:** `python -m scripts.chunk`

## Purpose
Split each `Document` into small, single-topic, labelled pieces ("chunks") that get embedded
and retrieved. Good chunks = good retrieval.

## Input / Output
- **In:** `data/processed/documents.json` (`list[Document]`, feature 01).
- **Out:** `data/processed/chunks.json` (`list[Chunk]`).

## Schema (`app/models.py`)
```python
class Chunk(BaseModel):
    id: str         # f"{doc_id}#{index}", e.g. "pages-35#2" — stable if the page is unchanged
    doc_id: str
    title: str      # document title
    url: str        # source link for citations
    section: str    # heading path, e.g. "Non Tax Revenue Management System > PAYMENT" ("" if none)
    text: str       # chunk body (what the LLM reads)
    modified: str
    embed_text      # @property: "{title} — {section}\n\n{text}"  <- what Phase 3 embeds
    word_count      # @property
```

## Algorithm (`chunker.py`, pure functions)
1. `split_sections(text, title)` — walk `#`…`######` lines with a heading stack, so each
   section knows its path (a `###` closes any open `###`/`####`). The heading equal to the
   page title is left out of the path (it's already in `title`). Heading-only sections are skipped.
2. `pack_paragraphs(body, size, overlap)` — greedily join whole paragraphs up to `chunk_size`
   chars. A paragraph longer than that is split on sentence ends (`_split_long`). Each new chunk
   in the same section starts with the previous chunk's last sentences up to `chunk_overlap`
   chars (`_tail`), only if it still fits.
3. `chunk_document(doc)` — sections → packed texts → `Chunk`s, dropping ones under
   `min_chunk_words`. If a doc has **no** body under any heading (e.g. Case Studies = list of
   titles), the whole text becomes the section so it isn't lost.
4. `dedupe_chunks` — drop chunks whose normalized text (lowercase, collapsed spaces) was seen before.

Chunks never cross section or document boundaries.

## Settings (`config.py`)
| Setting | Default | Meaning |
|---|---|---|
| `chunk_size` | 1000 | max chars per chunk (~150–200 words) |
| `chunk_overlap` | 150 | max chars of trailing sentences repeated at the start of the next chunk |
| `min_chunk_words` | 8 | smaller chunks are dropped |

## Last run (2026-09-24)
19 documents → **55 chunks**, words min/avg/max = 8/75/149. Service pages chunk per tab
(e.g. Public Sector Advisory → Introduction, Public Finance, Security Sector Reforms,
HR Advisory Services, Training and Capacity Building, Complimentary Advisory Services).

## Tests (`tests/test_chunker.py`)
Heading path + skipping page title, heading-only sections, paragraph packing, sentence split
for long paragraphs, overlap, ids/labels/`embed_text`, min-words filter, dedupe, headings-only doc.

## Known limitations / ideas
- Size is measured in characters, not model tokens (fine for Gemini's large limits).
- A person's bio split in two (Leadership) relies on `section` (their name) for context in the
  second part — `embed_text` carries it.
- Tuning `chunk_size`/`overlap` should be driven by the retrieval eval in feature 05.

"""TRANSFORM: Document text -> small, labelled Chunks. Pure functions, no I/O."""
import hashlib
import re
from typing import NamedTuple

from app.config import settings
from app.models import Chunk, Document

HEADING = re.compile(r"^(#{1,6}) (.+)$")
SENTENCE_END = re.compile(r"(?<=[.!?])\s+")        # split point after . ! ?


class Section(NamedTuple):
    path: list[str]    # heading path, outermost first
    body: str          # text under that heading (until the next heading)


def split_sections(text: str, title: str = "") -> list[Section]:
    """Cut text at markdown headings, tracking the heading path (like a table of contents)."""
    sections: list[Section] = []
    stack: list[tuple[int, str]] = []               # (level, heading) currently open
    lines: list[str] = []

    def flush() -> None:
        body = "\n".join(lines).strip()
        if body:                                    # heading-only sections carry no content
            path = [h for _, h in stack if h != title]  # page's own title heading is redundant
            sections.append(Section(path, body))
        lines.clear()

    for line in text.splitlines():
        match = HEADING.match(line)
        if not match:
            lines.append(line)
            continue
        flush()
        level = len(match.group(1))
        while stack and stack[-1][0] >= level:      # close same/deeper headings
            stack.pop()
        stack.append((level, match.group(2).strip()))
    flush()
    return sections


def _split_long(paragraph: str, size: int) -> list[str]:
    """Paragraph longer than size -> sentence groups <= size (a single huge sentence stays whole)."""
    parts: list[str] = []
    current = ""
    for sentence in SENTENCE_END.split(paragraph):
        if current and len(current) + 1 + len(sentence) > size:
            parts.append(current)
            current = sentence
        else:
            current = f"{current} {sentence}".strip()
    if current:
        parts.append(current)
    return parts


def _tail(text: str, max_chars: int) -> str:
    """Last whole sentences/lines of text fitting in max_chars (the overlap)."""
    units = [u for u in re.split(r"(?<=[.!?])\s+|\n+", text) if u.strip()]
    tail: list[str] = []
    for unit in reversed(units):
        if len(" ".join([unit] + tail)) > max_chars:
            break
        tail.insert(0, unit)
    return " ".join(tail)


def pack_paragraphs(body: str, size: int, overlap: int) -> list[str]:
    """Greedily join whole paragraphs up to size chars; each new chunk starts with an overlap tail."""
    pieces: list[str] = []
    for para in (p.strip() for p in body.split("\n\n")):
        if para:
            pieces.extend(_split_long(para, size) if len(para) > size else [para])

    chunks: list[str] = []
    current: list[str] = []
    for piece in pieces:
        if current and len("\n\n".join(current + [piece])) > size:
            chunks.append("\n\n".join(current))
            tail = _tail(chunks[-1], overlap)
            fits = tail and len(tail) + 2 + len(piece) <= size
            current = [tail, piece] if fits else [piece]
        else:
            current.append(piece)
    if current:
        chunks.append("\n\n".join(current))
    return chunks


def chunk_document(
    doc: Document,
    size: int = settings.chunk_size,
    overlap: int = settings.chunk_overlap,
    min_words: int = settings.min_chunk_words,
) -> list[Chunk]:
    sections = split_sections(doc.text, doc.title)
    if not sections:                                # headings only (e.g. a list of case-study
        sections = [Section([], doc.text)]          # titles) -> keep them as the content
    chunks: list[Chunk] = []
    for section in sections:
        for text in pack_paragraphs(section.body, size, overlap):
            if len(text.split()) < min_words:
                continue
            chunks.append(Chunk(
                id=f"{doc.id}#{len(chunks)}",
                doc_id=doc.id,
                title=doc.title,
                url=doc.url,
                section=" > ".join(section.path),
                text=text,
                modified=doc.modified,
            ))
    return chunks


def dedupe_chunks(chunks: list[Chunk]) -> list[Chunk]:
    """Drop chunks whose text (case/space-insensitive) already appeared — keeps the first."""
    seen: set[str] = set()
    unique: list[Chunk] = []
    for chunk in chunks:
        key = hashlib.md5(" ".join(chunk.text.lower().split()).encode()).hexdigest()
        if key not in seen:
            seen.add(key)
            unique.append(chunk)
    return unique

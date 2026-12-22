"""Data models (schemas) shared across all pipeline stages."""
from typing import Literal

from pydantic import BaseModel


class Document(BaseModel):
    """One cleaned page/post. This is the unit that later gets chunked."""
    id: str            # e.g. "pages-42"
    source_type: str   # "pages" | "posts"
    title: str
    url: str           # kept for source links in answers
    modified: str      # last-updated date (for re-sync later)
    text: str          # cleaned, markdown-like text

    @property
    def word_count(self) -> int:
        return len(self.text.split())


class Chunk(BaseModel):
    """One retrievable piece of a Document. This is the unit that gets embedded."""
    id: str            # "<doc_id>#<index>", e.g. "pages-35#2" — stable across runs
    doc_id: str
    title: str         # document title
    url: str           # source link for citations
    section: str       # heading path, e.g. "Public Sector Advisory > HR Advisory Services"
    text: str          # chunk body shown to the LLM
    modified: str

    @property
    def heading(self) -> str:
        """Title + section: gives short chunks context when embedded and cited."""
        return f"{self.title} — {self.section}" if self.section else self.title

    @property
    def word_count(self) -> int:
        return len(self.text.split())


class RetrievedChunk(Chunk):
    """A Chunk returned by vector search, with its similarity to the query."""
    score: float       # cosine similarity, 1 = same meaning, ~0 = unrelated


class ChatMessage(BaseModel):
    """One turn of conversation history (the widget sends recent turns with each question)."""
    role: Literal["user", "assistant"]
    content: str


class Source(BaseModel):
    title: str
    url: str


class Answer(BaseModel):
    answer: str
    sources: list[Source] = []

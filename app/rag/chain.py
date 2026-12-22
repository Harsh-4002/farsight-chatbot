"""ORCHESTRATE: question (+ history) -> retrieve -> prompt -> generate -> Answer with sources."""
import re
import time
from collections.abc import Iterator
from typing import NamedTuple

from app.config import settings
from app.logger import get_logger
from app.models import Answer, ChatMessage, RetrievedChunk, Source
from app.rag.generator import Generator
from app.rag.prompt import (
    REWRITE_PROMPT,
    SYSTEM_PROMPT,
    CitationStripper,
    build_messages,
    build_rewrite_messages,
    extract_citations,
)
from app.rag.retriever import Retriever

log = get_logger(__name__)

# Whole message is just a greeting / thanks -> reply without searching or calling the LLM
GREETING = re.compile(r"^\s*(hi|hello|hey|hiya|good (morning|afternoon|evening))\b[\s!.,]*$", re.I)
THANKS = re.compile(r"^\s*(thanks|thank you|thx|ok|okay|great|bye|goodbye)\b[\s!.,]*$", re.I)
# Follow-up that only makes sense with the conversation ("his background?", "the second one?",
# "what about Kenya?"). Anything else is searched as-is: the rewrite is a whole extra LLM call.
FOLLOW_UP = re.compile(
    r"\b(he|him|his|she|her|hers|they|them|their|it|its|this|that|these|those|there|"
    r"former|latter|same|more|else|another|other|first|second|third|last|previous)\b"
    r"|^\s*(and|but|also|so|what about|how about|why)\b",
    re.I,
)

GREETING_REPLY = ("Hello! I'm the Farsight Africa assistant. Ask me about our services, "
                  "projects, clients, team, or how to contact us.")
THANKS_REPLY = "You're welcome! Let me know if you have any other questions about Farsight Africa."
NOT_FOUND_REPLY = ("I couldn't find that on the Farsight Africa website. For anything else, "
                   "please get in touch through our contact page.")
ERROR_REPLY = "Sorry, I couldn't generate an answer right now. Please try again in a moment."


class Prepared(NamedTuple):
    """Everything decided before the LLM writes: either a ready reply, or a prompt to run."""
    reply: Answer | None                # set -> no LLM needed (greeting, nothing found)
    messages: list[ChatMessage]
    chunks: list[RetrievedChunk]
    search_query: str


class RagChain:
    def __init__(self, retriever: Retriever | None = None, generator: Generator | None = None):
        self.retriever = retriever or Retriever()
        self.generator = generator or Generator()

    def answer(self, question: str, history: list[ChatMessage] | None = None) -> Answer:
        started = time.perf_counter()
        prep = self._prepare(question, history)
        if prep.reply:
            return prep.reply

        text = self.generator.generate(SYSTEM_PROMPT, prep.messages)
        if not text:
            return Answer(answer=ERROR_REPLY)
        clean, sources = extract_citations(text, prep.chunks)
        self._log(question, prep, len(sources), started)
        return Answer(answer=clean, sources=sources or [self._contact()])  # uncited = "don't know"

    def answer_stream(
        self, question: str, history: list[ChatMessage] | None = None
    ) -> Iterator[tuple[str, str | list[Source]]]:
        """Yields ("delta", text) pieces as they are written, then ("sources", [...]) once."""
        started = time.perf_counter()
        prep = self._prepare(question, history)
        if prep.reply:
            yield "delta", prep.reply.answer
            yield "sources", prep.reply.sources
            return

        stripper, full = CitationStripper(), []
        pieces = self.generator.generate_stream(SYSTEM_PROMPT, prep.messages)
        try:
            for piece in pieces:
                full.append(piece)
                if visible := stripper.feed(piece):
                    yield "delta", visible
        finally:
            pieces.close()                          # close the Gemini stream now, in this thread
        if rest := stripper.flush():
            yield "delta", rest

        if not "".join(full).strip():
            yield "delta", ERROR_REPLY
            yield "sources", []
            return
        _, sources = extract_citations("".join(full), prep.chunks)
        self._log(question, prep, len(sources), started)
        yield "sources", sources or [self._contact()]

    def _prepare(self, question: str, history: list[ChatMessage] | None) -> Prepared:
        question = question.strip()
        history = (history or [])[-2 * settings.max_history_turns:]   # recent turns only

        if GREETING.match(question):
            return Prepared(Answer(answer=GREETING_REPLY), [], [], question)
        if THANKS.match(question):
            return Prepared(Answer(answer=THANKS_REPLY), [], [], question)

        search_query = self._standalone(question, history)
        chunks = self.retriever.retrieve(search_query)
        if not chunks:
            log.info("no relevant chunks for %r", search_query)
            return Prepared(Answer(answer=NOT_FOUND_REPLY, sources=[self._contact()]), [], [], search_query)

        # answer the same standalone question we searched with ("his" -> "Abdirisak's")
        messages = build_messages(search_query, chunks, history)
        return Prepared(None, messages, chunks, search_query)

    def _standalone(self, question: str, history: list[ChatMessage]) -> str:
        """Follow-ups like "what about Somalia?" can't be searched alone -> rewrite with history."""
        if not history:
            return question
        if not FOLLOW_UP.search(question) and len(question.split()) > 3:
            return question                         # already standalone -> skip the LLM call
        rewritten = self.generator.generate(REWRITE_PROMPT, build_rewrite_messages(question, history))
        return rewritten or question

    @staticmethod
    def _log(question: str, prep: Prepared, n_sources: int, started: float) -> None:
        log.info("q=%r search=%r top=%.3f chunks=%d sources=%d %.1fs",
                 question, prep.search_query, prep.chunks[0].score, len(prep.chunks), n_sources,
                 time.perf_counter() - started)

    @staticmethod
    def _contact() -> Source:
        return Source(title="Contact Us", url=settings.contact_url)

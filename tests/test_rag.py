from app.models import ChatMessage, RetrievedChunk
from app.rag import chain as chain_module
from app.rag.chain import RagChain
from app.rag.prompt import build_messages, extract_citations, format_context


def hit(n: int, url: str, score: float = 0.7) -> RetrievedChunk:
    return RetrievedChunk(id=f"d#{n}", doc_id="d", title=f"Page {n}", url=url, section="S",
                          text=f"fact {n}", modified="", score=score)


CHUNKS = [hit(1, "https://x/a"), hit(2, "https://x/b"), hit(3, "https://x/a")]


class FakeRetriever:
    def __init__(self, chunks):
        self.chunks, self.queries = chunks, []

    def retrieve(self, question):
        self.queries.append(question)
        return self.chunks


class FakeGenerator:
    def __init__(self, *replies):
        self.replies, self.calls = list(replies), []

    def generate(self, system, messages):
        self.calls.append((system, messages))
        return self.replies.pop(0)


def test_context_is_numbered_with_headings():
    ctx = format_context(CHUNKS[:2])
    assert ctx.startswith("<context>\n[1] Page 1 — S\nfact 1\n\n[2] Page 2 — S\nfact 2")


def test_messages_keep_history_then_question_with_context():
    history = [ChatMessage(role="user", content="hi"), ChatMessage(role="assistant", content="hello")]
    msgs = build_messages("Who is CEO?", CHUNKS[:1], history)
    assert msgs[:2] == history and msgs[-1].role == "user"
    assert msgs[-1].content.endswith("Question: Who is CEO?") and "[1] Page 1" in msgs[-1].content


def test_citations_stripped_and_deduped_by_url():
    text, sources = extract_citations("We do tax [1]. And media [2, 3]. Bad ref [9].", CHUNKS)
    assert text == "We do tax. And media. Bad ref."
    assert [s.url for s in sources] == ["https://x/a", "https://x/b"]   # [3] is same url as [1]


def test_answer_happy_path_returns_sources():
    gen = FakeGenerator("Farsight advises governments [2].")
    answer = RagChain(FakeRetriever(CHUNKS), gen).answer("What do you do?")
    assert answer.answer == "Farsight advises governments."
    assert [s.url for s in answer.sources] == ["https://x/b"]


def test_no_relevant_chunks_skips_llm_and_points_to_contact():
    gen = FakeGenerator()
    answer = RagChain(FakeRetriever([]), gen).answer("What is the weather in Paris?")
    assert gen.calls == [] and "couldn't find" in answer.answer
    assert answer.sources[0].url.endswith("/contact-us/")


def test_greeting_needs_no_search_or_llm():
    retriever, gen = FakeRetriever(CHUNKS), FakeGenerator()
    assert "Farsight Africa assistant" in RagChain(retriever, gen).answer("Hello!").answer
    assert retriever.queries == [] and gen.calls == []


def test_follow_up_is_rewritten_before_search():
    retriever = FakeRetriever(CHUNKS)
    gen = FakeGenerator("What work has Farsight done in Somalia?", "Lots [1].")
    history = [ChatMessage(role="user", content="Where do you work?"),
               ChatMessage(role="assistant", content="Kenya and Somalia.")]
    RagChain(retriever, gen).answer("what about Somalia?", history)
    assert retriever.queries == ["What work has Farsight done in Somalia?"]
    final_question = gen.calls[1][1][-1].content
    assert final_question.endswith("Question: What work has Farsight done in Somalia?")


def test_empty_llm_reply_gives_safe_error():
    answer = RagChain(FakeRetriever(CHUNKS), FakeGenerator("")).answer("What do you do?")
    assert "try again" in answer.answer and answer.sources == []


def test_history_trimmed(monkeypatch):
    monkeypatch.setattr(chain_module.settings, "max_history_turns", 1)
    gen = FakeGenerator("standalone q", "ok [1]")
    history = [ChatMessage(role="user", content=f"m{i}") for i in range(6)]
    RagChain(FakeRetriever(CHUNKS), gen).answer("and then?", history)
    final_messages = gen.calls[1][1]
    assert [m.content for m in final_messages[:-1]] == ["m4", "m5"]


def test_brand_name_removed_from_search_query():
    from app.rag.retriever import search_query
    assert search_query("What services does Farsight Africa offer?") == "What services does the company offer?"
    assert search_query("Is FARSIGHT AFRICA GROUP in Kenya?") == "Is the company in Kenya?"
    assert search_query("Who is the CEO?") == "Who is the CEO?"


def test_uncited_answer_points_to_contact_page():
    gen = FakeGenerator("We don't have that information.")
    answer = RagChain(FakeRetriever(CHUNKS), gen).answer("What is your revenue?")
    assert [s.url for s in answer.sources] == ["https://farsightafrica.com/contact-us/"]


def test_citation_stripper_matches_batch_result_for_every_split():
    from app.rag.prompt import CITATION, CitationStripper
    text = "We do tax [1]. Media too [2, 3]! Note [see below] and [4]"
    expected = CITATION.sub("", text).strip()
    for cut in range(len(text) + 1):                 # split the stream at every position
        s = CitationStripper()
        out = s.feed(text[:cut]) + s.feed(text[cut:]) + s.flush()
        assert out == expected, cut
    s = CitationStripper()                           # one character at a time
    assert "".join(s.feed(ch) for ch in text) + s.flush() == expected


class StreamingGenerator(FakeGenerator):
    def generate_stream(self, system, messages):
        self.calls.append((system, messages))
        yield from self.replies.pop(0)


def test_answer_stream_yields_clean_deltas_then_sources():
    gen = StreamingGenerator(["We advise ", "governments [", "2]", "."])
    events = list(RagChain(FakeRetriever(CHUNKS), gen).answer_stream("What do you do?"))
    text = "".join(v for k, v in events if k == "delta")
    assert text == "We advise governments."
    assert events[-1][0] == "sources" and [s.url for s in events[-1][1]] == ["https://x/b"]


def test_answer_stream_greeting_is_single_delta():
    events = list(RagChain(FakeRetriever(CHUNKS), StreamingGenerator()).answer_stream("hi"))
    assert events[0][0] == "delta" and "assistant" in events[0][1] and events[1] == ("sources", [])


def test_gemini_stream_closed_even_when_consumer_stops_early():
    closed = []

    class ClosingGenerator(FakeGenerator):
        def generate_stream(self, system, messages):
            try:
                yield from ["We ", "advise ", "[1]."]
            finally:
                closed.append(True)

    events = RagChain(FakeRetriever(CHUNKS), ClosingGenerator()).answer_stream("What do you do?")
    assert next(events)[0] == "delta"                # visitor leaves after the first piece
    events.close()
    assert closed == [True]                          # closed now, not later by the GC


def test_standalone_question_with_history_skips_rewrite():
    gen = FakeGenerator("The CEO is Abdirisak [1].")
    history = [ChatMessage(role="user", content="What services?"),
               ChatMessage(role="assistant", content="Four lines.")]
    RagChain(FakeRetriever(CHUNKS), gen).answer("Who is the CEO of the company?", history)
    assert len(gen.calls) == 1                       # answer only, no rewrite call


def test_referring_questions_are_rewritten():
    from app.rag.chain import FOLLOW_UP
    for q in ["What is his background?", "projects in the second one?", "what about Kenya?",
              "and their clients?", "tell me more"]:
        assert FOLLOW_UP.search(q), q
    for q in ["Who is the CEO?", "What services do you offer?", "How can I contact you?"]:
        assert not FOLLOW_UP.search(q), q

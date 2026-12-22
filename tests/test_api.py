import pytest
from fastapi.testclient import TestClient

from app.api.main import app
from app.api.ratelimit import RateLimiter
from app.api.routes import get_chain
from app.models import Answer, Source


class FakeStore:
    def __init__(self, n=57):
        self.n = n

    def count(self):
        return self.n


class FakeChain:
    def __init__(self, fail=False, chunks=57):
        self.fail, self.calls = fail, []
        self.retriever = type("R", (), {"store": FakeStore(chunks)})()

    def answer(self, question, history):
        self.calls.append((question, history))
        if self.fail:
            raise RuntimeError("secret internal detail")
        return Answer(answer="We advise governments.", sources=[Source(title="PSA", url="https://x/psa")])

    def answer_stream(self, question, history):
        yield "delta", "We advise "
        yield "delta", "governments."
        if self.fail:
            raise RuntimeError("boom")
        yield "sources", [Source(title="PSA", url="https://x/psa")]


@pytest.fixture
def client():
    chain = FakeChain()
    app.dependency_overrides[get_chain] = lambda: chain
    app.state.limiter = RateLimiter(limit=3)
    # no `with`: lifespan (real Gemini + Chroma) doesn't run in tests
    yield TestClient(app, raise_server_exceptions=False), chain
    app.dependency_overrides.clear()


def test_health(client):
    c, _ = client
    assert c.get("/health").json() == {"status": "ok", "chunks": 57}


def test_health_503_when_index_empty(client):
    c, _ = client
    app.dependency_overrides[get_chain] = lambda: FakeChain(chunks=0)
    assert c.get("/health").status_code == 503


def test_chat_returns_answer_and_sources(client):
    c, chain = client
    r = c.post("/chat", json={"message": "What do you do?",
                              "history": [{"role": "user", "content": "hi"}]})
    assert r.status_code == 200
    assert r.json() == {"answer": "We advise governments.",
                        "sources": [{"title": "PSA", "url": "https://x/psa"}]}
    assert chain.calls[0][1][0].content == "hi"


@pytest.mark.parametrize("body", [
    {"message": ""},
    {"message": "   "},
    {"message": "x" * 1001},
    {"message": "ok", "history": [{"role": "hacker", "content": "x"}]},
    {"message": "ok", "history": [{"role": "user", "content": "x"}] * 21},
])
def test_invalid_requests_rejected(client, body):
    c, chain = client
    assert c.post("/chat", json=body).status_code == 422
    assert chain.calls == []                         # never reached Gemini


def test_rate_limit_429_with_retry_after(client):
    c, _ = client
    codes = [c.post("/chat", json={"message": "q"}).status_code for _ in range(4)]
    assert codes == [200, 200, 200, 429]
    assert int(c.post("/chat", json={"message": "q"}).headers["Retry-After"]) > 0


def test_errors_are_generic(client):
    c, _ = client
    app.dependency_overrides[get_chain] = lambda: FakeChain(fail=True)
    r = c.post("/chat", json={"message": "q"})
    assert r.status_code == 500 and "secret" not in r.text


def test_stream_sends_deltas_sources_done(client):
    c, _ = client
    r = c.post("/chat/stream", json={"message": "What do you do?"})
    assert r.headers["content-type"].startswith("text/event-stream")
    assert r.text == (
        'event: delta\ndata: {"text": "We advise "}\n\n'
        'event: delta\ndata: {"text": "governments."}\n\n'
        'event: sources\ndata: [{"title": "PSA", "url": "https://x/psa"}]\n\n'
        "event: done\ndata: {}\n\n"
    )


def test_stream_failure_becomes_error_event(client):
    c, _ = client
    app.dependency_overrides[get_chain] = lambda: FakeChain(fail=True)
    text = c.post("/chat/stream", json={"message": "q"}).text
    assert "event: error" in text and "boom" not in text and text.endswith("event: done\ndata: {}\n\n")


def test_cors_allows_site_and_blocks_others(client):
    c, _ = client
    pre = {"Access-Control-Request-Method": "POST", "Access-Control-Request-Headers": "content-type"}
    ok = c.options("/chat", headers={"Origin": "https://farsightafrica.com", **pre})
    bad = c.options("/chat", headers={"Origin": "https://evil.example", **pre})
    assert ok.headers.get("access-control-allow-origin") == "https://farsightafrica.com"
    assert "access-control-allow-origin" not in bad.headers


def test_rate_limiter_window_resets():
    rl = RateLimiter(limit=1, window_s=0.05)
    assert rl.check("ip") == 0 and rl.check("ip") > 0
    import time; time.sleep(0.06)
    assert rl.check("ip") == 0


def test_stream_producer_finishes_even_if_client_leaves(client):
    import threading, time
    finished = threading.Event()

    class SlowChain(FakeChain):
        def answer_stream(self, question, history):
            yield "delta", "first "
            time.sleep(0.2)
            yield "delta", "second"
            yield "sources", []
            finished.set()

    c, _ = client
    app.dependency_overrides[get_chain] = lambda: SlowChain()
    with c.stream("POST", "/chat/stream", json={"message": "q"}) as r:
        next(r.iter_lines())                         # read one line, then disconnect
    assert finished.wait(2)                          # producer still ran to the end

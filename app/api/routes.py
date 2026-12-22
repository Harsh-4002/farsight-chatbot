"""HTTP endpoints. Thin: validate -> RagChain -> JSON / Server-Sent Events."""
import asyncio
import json
import threading
from collections.abc import AsyncIterator, Callable

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse

from app.api.schemas import ChatRequest, ChatResponse, HealthResponse
from app.logger import get_logger
from app.rag.chain import ERROR_REPLY, RagChain

log = get_logger(__name__)
router = APIRouter()


def get_chain(request: Request) -> RagChain:
    """Built once at startup (main.lifespan); tests override this dependency with a fake."""
    return request.app.state.chain


def rate_limit(request: Request) -> None:
    client = request.client.host if request.client else "unknown"
    wait = request.app.state.limiter.check(client)
    if wait:
        raise HTTPException(
            status_code=429,
            detail="Too many questions — please wait a moment and try again.",
            headers={"Retry-After": str(int(wait) + 1)},
        )


@router.get("/health", response_model=HealthResponse)
def health(chain: RagChain = Depends(get_chain)) -> HealthResponse:
    chunks = chain.retriever.store.count()
    if chunks == 0:                                 # API is up but can't answer anything
        raise HTTPException(status_code=503, detail="Index is empty — run python -m scripts.index")
    return HealthResponse(status="ok", chunks=chunks)


@router.post("/chat", response_model=ChatResponse, dependencies=[Depends(rate_limit)])
def chat(body: ChatRequest, chain: RagChain = Depends(get_chain)) -> ChatResponse:
    # sync def: FastAPI runs it in a thread pool, so blocking Gemini calls don't stall the server
    answer = chain.answer(body.message, body.history)
    return ChatResponse(**answer.model_dump())


@router.post("/chat/stream", dependencies=[Depends(rate_limit)])
def chat_stream(body: ChatRequest, chain: RagChain = Depends(get_chain)) -> StreamingResponse:
    """Server-Sent Events: `delta` {"text"} ... then `sources` [{"title","url"}], then `done`."""
    return StreamingResponse(
        _sse(chain, body),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},  # no proxy buffering
    )


async def _sse(chain: RagChain, body: ChatRequest) -> AsyncIterator[str]:
    """Relay events from a producer thread. If the visitor leaves mid-answer, only this relay
    stops; the producer still reads Gemini to the end and closes it in its own thread.
    (Letting the garbage collector close an abandoned Gemini stream on another thread
    deadlocked the HTTP connection pool and froze every later request.)"""
    loop = asyncio.get_running_loop()
    queue: asyncio.Queue[str | None] = asyncio.Queue()

    def put(item: str | None) -> None:
        try:
            loop.call_soon_threadsafe(queue.put_nowait, item)
        except RuntimeError:                        # event loop already closed (shutdown)
            pass

    threading.Thread(target=_produce, args=(chain, body, put), daemon=True).start()
    while (item := await queue.get()) is not None:
        yield item


def _produce(chain: RagChain, body: ChatRequest, put: Callable[[str | None], None]) -> None:
    """Runs in its own thread: consumes the whole answer stream, then signals the end (None)."""
    try:
        for kind, value in chain.answer_stream(body.message, body.history):
            if kind == "delta":
                put(_event("delta", {"text": value}))
            else:
                put(_event("sources", [s.model_dump() for s in value]))
    except Exception:                               # headers already sent -> report in-stream
        log.exception("stream failed for %r", body.message)
        put(_event("error", {"text": ERROR_REPLY}))
    finally:
        put(_event("done", {}))
        put(None)


def _event(name: str, data: object) -> str:
    return f"event: {name}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"

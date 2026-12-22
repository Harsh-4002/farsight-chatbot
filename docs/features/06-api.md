# Feature 06 — HTTP API (FastAPI)

**Status:** Done · **Package:** `app/api/` · **Run:** `uvicorn app.api.main:app --reload` (port 8000)

## Endpoints
| Method | Path | Request | Response |
|---|---|---|---|
| GET | `/health` | — | `{"status":"ok","chunks":57}`; **503** if the index is empty |
| POST | `/chat` | `ChatRequest` | `{"answer": str, "sources": [{"title","url"}]}` |
| POST | `/chat/stream` | `ChatRequest` | Server-Sent Events (below) |
| GET | `/docs` | — | FastAPI's interactive docs (try requests in the browser) |

```json
// ChatRequest
{"message": "What about the COO?",                       // 1-1000 chars, not blank
 "history": [{"role": "user", "content": "Who is the CEO?"},
             {"role": "assistant", "content": "Abdirisak M Aden ..."}],  // <= 20 items, role user|assistant
 "session_id": "optional, <= 100 chars, for logs"}
```
Stateless: the widget keeps the conversation and sends recent turns each time (server uses the last 8).

### Streaming format (`/chat/stream`)
```
event: delta     data: {"text": "Yes, we do! We make ..."}     (repeated; [n] markers already removed)
event: sources   data: [{"title": "Strategic Communication", "url": "https://..."}]
event: error     data: {"text": "Sorry, ..."}                  (only if generation failed mid-stream)
event: done      data: {}
```
It's a POST, so the browser uses `fetch()` + a stream reader (not `EventSource`, which is GET-only).
`X-Accel-Buffering: no` stops nginx from buffering the stream.

## Files
- `main.py` — app, **lifespan** builds `RagChain` once (Gemini clients + Chroma), CORS, error handlers.
- `routes.py` — endpoints; `get_chain` / `rate_limit` dependencies; SSE formatting.
- `schemas.py` — `ChatRequest` validation, `ChatResponse`, `HealthResponse`.
- `ratelimit.py` — thread-safe in-memory sliding window per client IP.
- Streaming core lives in Phase 5: `Generator.generate_stream`, `RagChain.answer_stream`,
  `CitationStripper` (removes `[n]` even when split across pieces, e.g. `"tax ["` + `"1]."`).

## Streaming deadlock (found 2026-09-24, fixed)
**Symptom:** after some use, every question hung forever (no bytes, not even an error);
`/health` still OK. **Cause** (macOS `sample` of the stuck process): a visitor reloaded the page
mid-answer, the abandoned Gemini stream generator was later closed by the **garbage collector
on another request's thread** while that thread held the HTTP connection-pool lock; closing
needed the same lock → the thread waited on itself, and every later Gemini call queued behind it.
**Fix:**
1. `routes._sse` no longer iterates the chain inside the response. `_produce` runs in its own
   thread, consumes `answer_stream` to the end, and pushes SSE strings to an `asyncio.Queue`
   (`loop.call_soon_threadsafe`). A disconnect only stops the relay; the producer finishes and
   closes Gemini in its own thread.
2. `Generator.generate_stream` and `RagChain.answer_stream` close the Gemini stream in
   `finally` — nothing is ever left for the GC.
Rule: **never let a network-backed generator be abandoned**; consume it or `close()` it where it was used.
Tests: `test_stream_producer_finishes_even_if_client_leaves`, `test_gemini_stream_closed_even_when_consumer_stops_early`.
Verified: 12 abandoned streams + 4 parallel questions, ×4 rounds → server keeps answering.

## Protection
| Concern | How |
|---|---|
| Other websites using our Gemini budget | CORS `allowed_origins` (farsightafrica.com, www., localhost:8000) |
| Abuse / cost | `rate_limit_per_minute=20` per IP → **429** + `Retry-After`; checked before body validation |
| Huge inputs | message ≤ 1000 chars, history ≤ 20 items, each ≤ 4000 chars → **422** |
| Leaking internals | Gemini errors → **503** "assistant is busy"; anything else → **500** generic; traces only in server logs |
| Hung requests | `gemini_timeout_s=30` on both Gemini clients |
| Blocking the server | endpoints are sync `def` → FastAPI runs them in a thread pool |

## Settings
`allowed_origins`, `rate_limit_per_minute`, `max_message_chars`, `max_history_messages`
(`.env` list syntax: `ALLOWED_ORIGINS=["https://farsightafrica.com"]`).

## Deployment notes (not done yet)
- **Behind a proxy/load balancer, run** `uvicorn app.api.main:app --proxy-headers --forwarded-allow-ips="*"`
  (or the proxy's IP). Otherwise every visitor appears as the proxy's IP and they all share
  one rate limit.
- The limiter is per process. With several workers/servers, move it to Redis.
- Ship `data/chroma/` (or run `python -m scripts.index` at build/start) — `/health` returns 503 without it.
- `GEMINI_API_KEY` from the environment, never baked into an image. HTTPS only.

## Verified (2026-09-24)
Live: `/health` ok (57 chunks); `/chat` "Who is the CEO?" → Abdirisak M Aden + source; follow-up
"What about the COO?" with history → Richard Manduku; `/chat/stream` delivered 4 deltas over ~0.7 s,
then sources, then done; 21st request/minute → 429 `Retry-After: 17`; CORS preflight allowed for
farsightafrica.com, rejected (400) for evil.example.
Tests: `tests/test_api.py` (fake chain, no network) — health/503, chat, 5 invalid bodies → 422
without calling the chain, rate limit + Retry-After, generic 500, SSE exact format, mid-stream
error event, CORS allow/deny, limiter window reset.

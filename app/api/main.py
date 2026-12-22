"""FastAPI app. Run from project root:  uvicorn app.api.main:app --reload"""
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from google.genai import errors as genai_errors

from app.api.ratelimit import RateLimiter
from app.api.routes import router
from app.config import BASE_DIR, settings
from app.logger import get_logger
from app.rag.chain import RagChain

log = get_logger(__name__)
FRONTEND = BASE_DIR / "frontend"


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Build the expensive objects ONCE (Gemini clients, Chroma), not per request."""
    app.state.chain = RagChain()
    log.info("ready: %d chunks indexed, model=%s", app.state.chain.retriever.store.count(),
             settings.chat_model)
    yield


app = FastAPI(title="Farsight Africa Chatbot API", version="1.0", lifespan=lifespan)
app.state.limiter = RateLimiter(settings.rate_limit_per_minute)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,         # only these sites' browsers may call us
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)
app.include_router(router)
app.mount("/static", StaticFiles(directory=FRONTEND), name="static")   # /static/widget.js


@app.get("/demo", include_in_schema=False)
def demo() -> FileResponse:
    """Test page with the chat bubble: http://localhost:8000/demo"""
    return FileResponse(FRONTEND / "demo.html")


@app.exception_handler(genai_errors.APIError)
async def gemini_error(request: Request, exc: genai_errors.APIError) -> JSONResponse:
    log.error("Gemini error on %s: %s", request.url.path, exc)
    return JSONResponse(status_code=503, content={"detail": "The assistant is busy — please try again shortly."})


@app.exception_handler(Exception)
async def unexpected_error(request: Request, exc: Exception) -> JSONResponse:
    log.exception("unhandled error on %s", request.url.path)   # full trace in server logs only
    return JSONResponse(status_code=500, content={"detail": "Something went wrong. Please try again."})

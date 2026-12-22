"""Central settings. Every value can be overridden from .env (12-factor config)."""
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BASE_DIR / ".env", extra="ignore")

    # --- Source (WordPress REST API) ---
    wp_base_url: str = "https://farsightafrica.com/wp-json/wp/v2"
    wp_post_types: list[str] = ["pages", "posts"]
    wp_fields: str = "id,title,link,content,modified"
    request_delay: float = 1.0          # seconds between requests (politeness)
    request_timeout: int = 20
    max_retries: int = 3
    user_agent: str = "FarsightChatbot/0.1 (learning project)"
    contact_url: str = "https://farsightafrica.com/contact-us/"  # footer (offices) scraped from here

    # --- Chunking ---
    chunk_size: int = 1000              # max characters per chunk (~150-200 words)
    chunk_overlap: int = 150            # max characters of trailing sentences repeated in next chunk
    min_chunk_words: int = 8            # smaller chunks are dropped (heading scraps)

    # --- Gemini ---
    gemini_api_key: str = ""
    gemini_timeout_s: int = 30          # per request; a stuck call must not freeze the chat
    embedding_model: str = "gemini-embedding-2"
    embedding_dim: int = 768            # 128-3072; model auto-normalizes truncated vectors
    embedding_batch_size: int = 16      # texts per request (request limit: 8,192 tokens total)

    chat_model: str = "gemini-3.5-flash-lite"  # fast + cheap; gemini-3.8-flash for harder questions
    temperature: float = 0.2            # low = factual, repeatable answers
    max_output_tokens: int = 800        # includes any "thinking" tokens

    # --- RAG ---
    top_k: int = 8                      # chunks per question (~600 words; chunks avg 75 words)
    min_similarity: float = 0.60        # below this a chunk is "not relevant" (off-topic ~0.50)
    max_history_turns: int = 4          # user+assistant pairs kept for follow-up questions

    # --- API ---
    allowed_origins: list[str] = [      # browsers may call the API only from these sites
        "https://farsightafrica.com",
        "https://www.farsightafrica.com",
        "http://localhost:8000",
        "http://127.0.0.1:8000",
    ]
    rate_limit_per_minute: int = 20     # per client IP; each question costs Gemini calls
    max_message_chars: int = 1000
    max_history_messages: int = 20      # longer history is rejected (server keeps last 8 anyway)

    # --- Vector store (ChromaDB) ---
    chroma_collection: str = "farsight_chunks"

    # --- Paths ---
    raw_dir: Path = BASE_DIR / "data" / "raw"
    processed_dir: Path = BASE_DIR / "data" / "processed"
    chroma_dir: Path = BASE_DIR / "data" / "chroma"
    image_text_file: Path = BASE_DIR / "data" / "manual" / "image_text.json"  # committed, hand-written


settings = Settings()

"""EMBED: text -> vectors with Gemini. The only module that calls the embedding API."""
from google import genai
from google.genai import types

from app.config import settings
from app.logger import get_logger

log = get_logger(__name__)


# gemini-embedding-2 has no task_type parameter: the task goes inside the text.
# Formats from https://ai.google.dev/gemini-api/docs/embeddings (retrieval).
def document_prompt(title: str, text: str) -> str:
    return f"title: {title or 'none'} | text: {text}"


def query_prompt(question: str) -> str:
    return f"task: search result | query: {question}"


class Embedder:
    def __init__(
        self,
        api_key: str = settings.gemini_api_key,
        model: str = settings.embedding_model,
        dim: int = settings.embedding_dim,
        batch_size: int = settings.embedding_batch_size,
    ):
        if not api_key:
            raise ValueError("GEMINI_API_KEY is empty — add it to .env")
        self.model = model
        self.dim = dim
        self.batch_size = batch_size
        self.client = genai.Client(
            api_key=api_key,
            http_options=types.HttpOptions(
                timeout=settings.gemini_timeout_s * 1000,               # SDK expects milliseconds
                retry_options=types.HttpRetryOptions(attempts=4, initial_delay=2.0),  # retry 429/5xx with backoff
            ),
        )

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """texts should already be formatted with document_prompt()."""
        vectors: list[list[float]] = []
        for start in range(0, len(texts), self.batch_size):
            vectors.extend(self._embed(texts[start:start + self.batch_size]))
            log.info("embedded %d/%d", len(vectors), len(texts))
        return vectors

    def embed_query(self, question: str) -> list[float]:
        return self._embed([query_prompt(question)])[0]

    def _embed(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        result = self.client.models.embed_content(
            model=self.model,
            # one Content per text -> one vector each (a plain list would be merged into ONE vector)
            contents=[types.Content(parts=[types.Part.from_text(text=t)]) for t in texts],
            config=types.EmbedContentConfig(output_dimensionality=self.dim),
        )
        vectors = [e.values for e in result.embeddings]
        if len(vectors) != len(texts):                          # guard against silent aggregation
            raise RuntimeError(f"asked for {len(texts)} embeddings, got {len(vectors)}")
        return vectors

"""GENERATE: messages -> answer text with Gemini. The only module that calls the chat model."""
from collections.abc import Iterator

from google import genai
from google.genai import types

from app.config import settings
from app.logger import get_logger
from app.models import ChatMessage

log = get_logger(__name__)


class Generator:
    def __init__(
        self,
        api_key: str = settings.gemini_api_key,
        model: str = settings.chat_model,
        temperature: float = settings.temperature,
        max_output_tokens: int = settings.max_output_tokens,
    ):
        if not api_key:
            raise ValueError("GEMINI_API_KEY is empty — add it to .env")
        self.model = model
        self.temperature = temperature
        self.max_output_tokens = max_output_tokens
        self.client = genai.Client(
            api_key=api_key,
            http_options=types.HttpOptions(
                timeout=settings.gemini_timeout_s * 1000,               # SDK expects milliseconds
                retry_options=types.HttpRetryOptions(attempts=4, initial_delay=2.0),  # retry 429/503 "overloaded"
            ),
        )

    def generate(self, system: str, messages: list[ChatMessage]) -> str:
        """Returns "" if the model produced no text (e.g. hit max_output_tokens while thinking)."""
        response = self.client.models.generate_content(**self._request(system, messages))
        if not response.text:
            reason = response.candidates[0].finish_reason if response.candidates else "no candidates"
            log.warning("empty response from %s (finish_reason=%s)", self.model, reason)
            return ""
        return response.text.strip()

    def generate_stream(self, system: str, messages: list[ChatMessage]) -> Iterator[str]:
        """Yields text pieces as the model writes them (for the chat widget).
        The HTTP stream is closed here, in this thread, even if the caller stops early — never
        left to the garbage collector (see docs/features/06-api.md, "streaming deadlock")."""
        stream = self.client.models.generate_content_stream(**self._request(system, messages))
        try:
            for chunk in stream:
                if chunk.text:
                    yield chunk.text
        finally:
            close = getattr(stream, "close", None)
            if close:
                close()

    def _request(self, system: str, messages: list[ChatMessage]) -> dict:
        return {
            "model": self.model,
            "contents": [
                types.Content(
                    role="user" if m.role == "user" else "model",   # Gemini calls the assistant "model"
                    parts=[types.Part.from_text(text=m.content)],
                )
                for m in messages
            ],
            "config": types.GenerateContentConfig(
                system_instruction=system,
                temperature=self.temperature,
                max_output_tokens=self.max_output_tokens,
                automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
            ),
        }

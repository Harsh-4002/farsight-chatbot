"""HTTP request/response shapes. Validation here keeps oversized input away from Gemini."""
from pydantic import BaseModel, Field, field_validator

from app.config import settings
from app.models import Answer, ChatMessage


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=settings.max_message_chars)
    history: list[ChatMessage] = Field(default_factory=list, max_length=settings.max_history_messages)
    session_id: str | None = Field(default=None, max_length=100)   # for log correlation only

    @field_validator("message")
    @classmethod
    def not_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("message is blank")
        return v

    @field_validator("history")
    @classmethod
    def history_items_short(cls, v: list[ChatMessage]) -> list[ChatMessage]:
        if any(len(m.content) > 4 * settings.max_message_chars for m in v):
            raise ValueError("history item too long")
        return v


class ChatResponse(Answer):
    """Same as Answer: {"answer": str, "sources": [{"title", "url"}]}."""


class HealthResponse(BaseModel):
    status: str
    chunks: int

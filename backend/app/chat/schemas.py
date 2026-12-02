"""Schemas for the chat API."""

import uuid
from datetime import datetime

from pydantic import BaseModel, Field


class ThreadCreateRequest(BaseModel):
    """Request to create a conversation thread."""

    title: str | None = Field(default=None, max_length=200)


class ThreadResponse(BaseModel):
    """Conversation thread returned by the API."""

    id: uuid.UUID
    title: str | None
    created_at: datetime
    updated_at: datetime


class MessageResponse(BaseModel):
    """Chat message returned in thread history."""

    id: uuid.UUID
    role: str
    content: str
    created_at: datetime
    message_data: dict[str, object] | None = None


class ChatRequest(BaseModel):
    """Request to generate a response in a thread."""

    thread_id: uuid.UUID
    message: str = Field(min_length=1, max_length=10_000)

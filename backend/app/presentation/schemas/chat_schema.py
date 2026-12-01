from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=16000)
    session_id: UUID | None = None


class ChatResumeRequest(BaseModel):
    session_id: UUID
    approved: bool
    feedback: str = Field(default="", max_length=4000)


class SessionUpdateRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=160)


class SessionResponse(BaseModel):
    id: UUID
    agent_id: UUID
    title: str
    created_at: datetime


class MessageResponse(BaseModel):
    id: UUID
    session_id: UUID
    role: str
    content: str
    tool_name: str | None = None
    model_used: str | None = None
    key_alias: str | None = None
    created_at: datetime

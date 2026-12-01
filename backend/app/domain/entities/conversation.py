from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Literal
from uuid import UUID, uuid4

MessageRole = Literal["user", "assistant", "tool"]
StreamEventType = Literal[
    "token",
    "tool_start",
    "tool_end",
    "plan",
    "interrupt",
    "meta",
    "done",
    "error",
]


@dataclass
class ChatMessage:
    """Single message within a conversation session."""

    session_id: UUID
    role: MessageRole
    content: str
    tool_name: str | None = None
    model_used: str | None = None
    key_alias: str | None = None
    id: UUID = field(default_factory=uuid4)
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


@dataclass
class ConversationSession:
    """Conversation thread bound to a specific agent."""

    agent_id: UUID
    title: str = "New conversation"
    id: UUID = field(default_factory=uuid4)
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


@dataclass
class AgentStreamEvent:
    """Streaming event emitted while running an agent turn."""

    type: StreamEventType
    content: str = ""
    tool_name: str | None = None
    model_used: str | None = None
    key_alias: str | None = None

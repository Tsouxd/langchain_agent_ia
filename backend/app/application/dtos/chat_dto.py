from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True)
class RunChatDTO:
    """Input data for executing a user turn against an agent."""

    agent_id: UUID
    message: str
    session_id: UUID | None = None
    owner_id: UUID | None = None


@dataclass(frozen=True)
class ResumeChatDTO:
    """Input data for resuming a paused autonomous agent execution."""

    agent_id: UUID
    session_id: UUID
    approved: bool
    feedback: str = ""
    owner_id: UUID | None = None

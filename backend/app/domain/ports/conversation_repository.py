from abc import ABC, abstractmethod
from uuid import UUID

from app.domain.entities.conversation import ChatMessage, ConversationSession


class ConversationRepository(ABC):
    """Port for persisting conversation sessions and chat messages."""

    @abstractmethod
    async def create_session(self, session: ConversationSession) -> ConversationSession:
        """Create a new conversation session."""

    @abstractmethod
    async def get_session(self, session_id: UUID) -> ConversationSession | None:
        """Fetch a session by ID."""

    @abstractmethod
    async def list_sessions_by_agent(self, agent_id: UUID) -> list[ConversationSession]:
        """List all sessions belonging to an agent."""

    @abstractmethod
    async def rename_session(self, session_id: UUID, title: str) -> ConversationSession | None:
        """Update the title of an existing session."""

    @abstractmethod
    async def delete_session(self, session_id: UUID) -> bool:
        """Delete a session and its messages. Return True if deleted."""

    @abstractmethod
    async def add_message(self, message: ChatMessage) -> ChatMessage:
        """Append a message to a conversation session."""

    @abstractmethod
    async def list_messages(self, session_id: UUID) -> list[ChatMessage]:
        """Return ordered messages for a session."""

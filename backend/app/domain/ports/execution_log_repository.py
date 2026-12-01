from abc import ABC, abstractmethod
from uuid import UUID

from app.domain.entities.execution_log import ExecutionLog


class ExecutionLogRepository(ABC):
    """Port for persisting and querying agent execution logs."""

    @abstractmethod
    async def add(self, log: ExecutionLog) -> ExecutionLog:
        """Persist an execution log entry."""

    @abstractmethod
    async def list_by_agent(self, agent_id: UUID, limit: int = 50) -> list[ExecutionLog]:
        """Return recent execution logs for a specific agent."""

    @abstractmethod
    async def list_by_owner(self, owner_id: UUID, limit: int = 50) -> list[ExecutionLog]:
        """Return recent execution logs for agents owned by a user."""

    @abstractmethod
    async def list_recent(self, limit: int = 50) -> list[ExecutionLog]:
        """Return recent execution logs across all agents."""

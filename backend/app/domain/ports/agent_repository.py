from abc import ABC, abstractmethod
from uuid import UUID

from app.domain.entities.agent import AgentConfig


class AgentRepository(ABC):
    """Port for persisting and querying AI agent configurations."""

    @abstractmethod
    async def create(self, agent: AgentConfig) -> AgentConfig:
        """Persist a new agent configuration."""

    @abstractmethod
    async def get_by_id(self, agent_id: UUID) -> AgentConfig | None:
        """Retrieve an agent by its UUID."""

    @abstractmethod
    async def list_all(self) -> list[AgentConfig]:
        """Return all configured agents."""

    @abstractmethod
    async def list_by_owner(self, owner_id: UUID) -> list[AgentConfig]:
        """Return all agents owned by the given user."""

    @abstractmethod
    async def claim_unowned_agents(self, owner_id: UUID) -> int:
        """Assign agents with null owner_id to the given user."""

    @abstractmethod
    async def update(self, agent: AgentConfig) -> AgentConfig:
        """Update an existing agent configuration."""

    @abstractmethod
    async def delete(self, agent_id: UUID) -> bool:
        """Delete an agent by ID. Return True if deleted."""
